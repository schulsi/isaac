import asyncio
from datetime import date, datetime, timedelta, timezone
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ntfy_client
from notifications import daily_summary
from config import settings
from models.team import TeamMember, MemberTraining
from models import Plant, AppSetting, Base, Task, TaskCategory, WeatherReading
from routers.tasks import assignment_channels
from services import scheduler
from services.email import EmailService
from services.health_monitor import HealthCheck, send_health_alert


class NotificationChannelsTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        self.db = await self.enterAsyncContext(sessions())
        self.enterContext(patch.object(scheduler, "async_session", sessions))
        self.enterContext(patch("models.database.async_session", sessions))
        self.enterContext(patch.object(scheduler, "scheduler_service", None))
        self.enterContext(patch.object(settings, "is_dev_instance", False))
        self.enterContext(patch.object(settings, "ntfy_topic", "test"))
        self.push = self.enterContext(patch.object(ntfy_client, "publish", return_value=True))
        self.mail = AsyncMock(spec=EmailService)
        self.enterContext(patch.object(EmailService, "get_configured_service", return_value=self.mail))
        self.service = scheduler.SchedulerService()

    async def configure(self, **values):
        self.db.add_all(AppSetting(key=k, value=v) for k, v in values.items())
        await self.db.commit()

    async def test_weather_email_only_and_deduplication(self):
        await self.configure(ntfy_weather="false", email_recipients="mail@example.org")
        for temperature in (34, 34, 30):
            await self.service.weather_service.check_alerts(self.db, WeatherReading(temp_outdoor=temperature))
        self.assertEqual(self.mail.send_weather_alert.await_count, 2)
        self.push.assert_not_awaited()

    async def test_weather_push_only(self):
        await self.configure(email_alerts_enabled="false", email_recipients="mail@example.org")
        await self.service.weather_service.check_alerts(self.db, WeatherReading(temp_outdoor=30))
        self.push.assert_awaited_once()
        self.mail.send_weather_alert.assert_not_awaited()

    async def test_assignment_push_without_mail(self):
        await self.configure(ntfy_assignments="true", email_assignments="false")
        for task in [Task(title="Shared"), Task(title="Private", visibility="member_only"),
                     Task(title="Worker", assigned_to_worker_id=1)]:
            self.assertFalse(await assignment_channels(self.db, task))
        await asyncio.sleep(0)
        self.push.assert_awaited_once_with("📋 Task assigned · Isaac", "Shared")

    async def test_system_both_channels(self):
        await self.configure(ntfy_system="true", email_recipients="mail@example.org")
        await send_health_alert(self.db, [HealthCheck("disk", "critical", "details")], "critical")
        self.assertEqual(self.mail.send_email.await_args.kwargs["to"], "mail@example.org")
        self.assertEqual(self.push.await_args.args[1], "disk: critical")

    async def test_upcoming_tasks_respect_categories_without_smtp(self):
        for category in (TaskCategory.ANIMAL_CARE, TaskCategory.PLANT_CARE):
            self.db.add(Task(title=category.value, category=category, due_date=date.today(),
                             reminder_alerts=[60], notify_email=False))
        await self.configure(notify_animal_care="ntfy", notify_plant_care="")
        await self.service.check_upcoming_tasks()
        self.push.assert_awaited_once()
        self.assertIn("animal_care", self.push.await_args.args[1])
        self.mail.send_task_reminder.assert_not_awaited()

    def test_summary_sections(self):
        tasks = [Task(title="Feed hens"), Task(title="Check seedlings", due_time="08:30")]
        self.assertEqual(daily_summary(tasks, 1, None, []).splitlines(), [
            "🔴 Overdue (1)", "• Feed hens", "📋 Today (1)", "08:30  Check seedlings",
        ])
        self.assertEqual(daily_summary([], 0, None, []), "✓ No tasks due today")

    async def test_summary_without_smtp(self):
        self.db.add_all([Task(title="Shared"), Task(title="Private", visibility="member_only")])
        await self.configure(email_daily_digest="false", ntfy_daily_digest="true")
        self.service.forecast_service.get_forecast_simple = AsyncMock(return_value=[])
        with patch("httpx.AsyncClient.get", side_effect=RuntimeError("offline")):
            await self.service.send_daily_digest()
            await self.service.send_daily_digest()
        self.push.assert_awaited_once()
        self.assertIn("Shared", self.push.await_args.args[1])
        self.assertNotIn("Private", self.push.await_args.args[1])
        self.mail.send_daily_digest.assert_not_awaited()

    async def test_cold_protection_without_smtp(self):
        await self.configure(email_cold_protection="false", ntfy_cold_protection="true")
        await self.service.send_cold_protection_email([Plant(name="Lemon")], 32, "17:00")
        self.push.assert_awaited_once()
        self.assertIn("Lemon", self.push.await_args.args[1])
        self.assertIn("0.0 °C", self.push.await_args.args[1])
        self.mail.send_cold_protection_reminder.assert_not_awaited()

    async def test_team_digest_counts_only(self):
        self.db.add(TeamMember(id=1, name="Private"))
        self.db.add(MemberTraining(member_id=1, name="Course", next_due=datetime.now() - timedelta(days=1)))
        await self.configure(ntfy_team_alerts_digest="true")
        await self.service.send_team_alerts_digest()
        self.push.assert_awaited_once()
        message = self.push.await_args.args[1]
        self.assertIn("Training: 1", message)
        self.assertNotIn("Private", message)
        self.mail.send_team_alerts_digest.assert_not_awaited()

    async def test_scheduled_reminders_once_per_interval(self):
        self.enterContext(patch.object(settings, "timezone", "UTC"))
        now = datetime.now(timezone.utc)
        minutes = 60 if now.hour == 23 else 0
        due = now + timedelta(minutes=minutes + 3)
        if due.strftime("%H:%M") == "00:00":
            minutes += 60
            due += timedelta(hours=1)
        for title, visibility in [("Shared", "schedule"), ("Private", "member_only")]:
            self.db.add(Task(title=title, visibility=visibility, due_date=due.date(),
                             due_time=due.strftime("%H:%M"), reminder_alerts=[minutes]))
        await self.configure(notify_general="ntfy")
        with patch.object(self.service, "send_task_reminder_email") as send_email:
            await self.service.check_reminder_alerts()
            await self.service.check_reminder_alerts()
            send_email.assert_not_awaited()
        self.push.assert_awaited_once()
        self.assertIn("Shared", self.push.await_args.args[1])

from datetime import datetime, timedelta
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import ntfy_client
from config import settings
from models import AppSetting, Base, GardenBed, Seed, WeatherReading
from routers import garden
from services.email import EmailService
from services.garden_reminders import send_garden_reminders
from services.weather import DWDForecastService


class GardenTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.db = await self.enterAsyncContext(async_sessionmaker(engine, expire_on_commit=False)())
        self.enterContext(patch.object(settings, "ntfy_topic", "garden-test"))
        self.push = self.enterContext(patch.object(ntfy_client, "publish", return_value=True))
        self.weather = self.enterContext(patch.object(DWDForecastService, "get_current_observation", return_value=None))
        self.mail = AsyncMock(spec=EmailService)
        self.enterContext(patch.object(EmailService, "get_configured_service", return_value=self.mail))
        self.start = datetime(2027, 3, 27, 10, tzinfo=ZoneInfo("Europe/Berlin"))
        self.db.add_all([Seed(name="Tomato"), GardenBed(name="North"),
                         AppSetting(key="email_recipients", value="garden@example.org")])
        await self.db.commit()

    async def plant(self, **options):
        data = garden.PlantingEventCreate(seed_id=1, activity_type="direct_sow",
            start_date="2027-03-27", care_plan={"planting_time": "10:00", **options})
        return await garden.create_planting_event(data, self.db)

    async def check(self, days=0, hour=8, minute=0):
        now = self.start.replace(hour=hour, minute=minute) + timedelta(days=days)
        await send_garden_reminders(self.db, now)

    async def test_complete_then_care_across_dst_and_stop_at_harvest(self):
        event = await self.plant(water_days=1, fertilize_days=2, harvest_days=3)
        await self.check(hour=9, minute=59)
        self.push.assert_not_awaited()
        await self.check(hour=10)
        await self.check(hour=10, minute=1)
        self.push.assert_awaited_once()
        await garden.complete_planting_event(event["id"], self.db)
        for day in range(1, 5):
            await self.check(day)
        self.assertEqual(self.push.await_count, 5)
        self.assertEqual(self.mail.send_email.await_count, 5)
        messages = [call.args[1] for call in self.push.await_args_list]
        self.assertEqual(self.push.await_args_list[1].args[0], "💧 Garden · Isaac")
        self.assertIn("\n🕒 28.03.2027 · 08:00", messages[1])
        self.assertIn("(28.03.2027 08:00)", self.mail.send_email.await_args_list[1].args[1])
        self.assertIn("Fertilize", messages[3])
        self.assertIn("harvest", messages[-1])

    async def test_rain_skips_water_only(self):
        await self.plant(water_days=1, rain_mm=5, fertilize_days=1, channel="ntfy")
        for hour, total in [(11, 0.1), (12, 0.4)]:
            stamp = self.start.replace(hour=hour).astimezone().replace(tzinfo=None)
            self.db.add(WeatherReading(reading_time=stamp, rain_daily=total))
        await self.db.commit()
        await self.check(1)
        self.weather.assert_not_awaited()
        self.push.assert_awaited_once()
        self.assertIn("Fertilize", self.push.await_args.args[1])
        self.mail.send_email.assert_not_awaited()

    async def test_no_rain_data_and_email_only(self):
        await self.plant(water_days=1, rain_mm=5, channel="email")
        await self.check(1)
        self.mail.send_email.assert_awaited_once()
        self.push.assert_not_awaited()

    async def test_bed_edit_and_removal(self):
        data = garden.BedPlantingCreate(seed_id=1, planted_date="2027-03-27",
            care_plan={"planting_time": "10:00", "water_days": 1, "harvest_days": 30})
        planting = await garden.add_bed_planting(1, data, self.db)
        self.assertEqual(planting["expected_harvest_date"], "2027-04-26")
        update = garden.BedPlantingUpdate(planted_date="2027-03-28")
        await garden.update_bed_planting(1, planting["id"], update, self.db)
        await self.check(hour=10)
        self.push.assert_not_awaited()
        await self.check(1, hour=10)
        self.assertIn("North", self.push.await_args.args[1])
        await garden.remove_bed_planting(1, planting["id"], self.db)
        await self.check(2)
        self.push.assert_awaited_once()

    async def test_succession_and_category_gate(self):
        self.db.add(AppSetting(key="notify_plant_care", value="ntfy"))
        data = garden.SuccessionCreate(seed_id=1, activity_type="direct_sow",
            first_date="2027-03-27", interval_weeks=1, num_plantings=2,
            care_plan={"planting_time": "10:00"})
        await garden.create_succession_planting(data, self.db)
        await self.check(hour=10)
        await self.check(7, hour=10)
        self.assertEqual(self.push.await_count, 2)
        self.mail.send_email.assert_not_awaited()

    async def test_disable_and_legacy(self):
        event = await self.plant(water_days=1)
        await garden.update_planting_event(event["id"], garden.PlantingEventUpdate(care_plan=None), self.db)
        await self.check(hour=10)
        await self.check(1)
        self.push.assert_not_awaited()
        self.mail.send_email.assert_not_awaited()

    def test_invalid_times_and_intervals(self):
        for options in ({"planting_time": "24:01"}, {"water_days": 0}, {"rain_mm": 4}):
            with self.assertRaises(ValidationError):
                garden.CarePlan.model_validate({"planting_time": "10:00", **options})

    async def test_reschedule_and_dwd_fallback(self):
        event = await self.plant(water_days=1, rain_mm=5)
        update = garden.PlantingEventUpdate(start_date="2027-03-28")
        await garden.update_planting_event(event["id"], update, self.db)
        await self.check(hour=10)
        await self.check(1)
        self.push.assert_not_awaited()
        await self.check(1, hour=10)
        self.weather.return_value = {"timestamp": "2027-03-29T08:00:00+02:00", "rain_today": 0.3}
        await self.check(2)
        self.weather.assert_awaited_once()
        self.push.assert_awaited_once()
        self.mail.send_email.assert_awaited_once()

    async def test_retry_failed_channel_only(self):
        await self.plant()
        self.push.side_effect = [False, True]
        for minute in [0, 1, 5, 6, 10]:
            await self.check(hour=10, minute=minute)
        self.assertEqual(self.push.await_count, 2)
        self.mail.send_email.assert_awaited_once()

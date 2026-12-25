"""Shared channel preferences for operational notifications."""
from sqlalchemy import select

from config import settings
from models.settings import AppSetting

TASK_KEYS = {
    "animal_care": "notify_animal_care",
    "plant_care": "notify_plant_care",
    "home_maintenance": "notify_maintenance",
    "equipment": "notify_maintenance",
}
DEFAULTS = {
    "notify_general": ("email,ntfy", "Other task reminders"),
    "ntfy_weather": ("true", "Push new weather warnings"),
    "ntfy_daily_digest": ("false", "Push the daily summary"),
    "ntfy_team_alerts_digest": ("false", "Push team alert counts"),
    "ntfy_cold_protection": ("false", "Push sunset protection reminders"),
    "ntfy_assignments": ("false", "Push new task assignments"),
    "ntfy_system": ("false", "Push system warnings"),
    "email_cold_protection": ("true", "Email sunset protection reminders"),
    "email_assignments": ("true", "Email new task assignments"),
    "email_system": ("true", "Email system warnings"),
    "notify_animal_care": ("dashboard,email,calendar,ntfy", "Animal care tasks"),
    "notify_plant_care": ("dashboard,email,calendar,ntfy", "Plant care tasks"),
    "notify_maintenance": ("dashboard,email,calendar,ntfy", "Maintenance tasks"),
}


async def preferences(db, *keys):
    values = {key: DEFAULTS.get(key, ("", ""))[0] for key in keys}
    rows = await db.execute(select(AppSetting.key, AppSetting.value).where(AppSetting.key.in_(keys)))
    values.update({key: value for key, value in rows if value is not None})
    return values


def shared_task(task):
    return not task.assigned_to_worker_id and task.visibility != "member_only"


async def task_channels(db):
    values = await preferences(db, "notify_general", *set(TASK_KEYS.values()))
    return {key: {c.strip() for c in value.lower().split(",")} for key, value in values.items()}


def reminder_channels(task, channels):
    category = task.category.value if task.category else None
    enabled = channels[TASK_KEYS.get(category, "notify_general")]
    if not shared_task(task) or not settings.ntfy_topic.strip():
        return enabled - {"ntfy"}
    return enabled


def daily_summary(tasks, overdue_count, weather, alerts):
    lines = []
    if weather:
        temperatures = [f"{(float(weather[k]) - 32) / 1.8:.1f} °C"
                        for k in ("low", "high") if weather.get(k) is not None]
        forecast = " · ".join(filter(None, [weather.get("conditions"), *temperatures]))
        if forecast:
            lines.append(f"🌡️ {forecast}")
    lines.extend(f"⚠️ {a['title']}" for a in alerts)
    if not tasks:
        lines.append("✓ No tasks due today")
    # The scheduler supplies overdue tasks first, then today's tasks in time order.
    visible = tasks[:10]
    if overdue_count:
        lines.append(f"🔴 Overdue ({overdue_count})")
        lines.extend(f"• {task.title}" for task in visible[:overdue_count])
    if len(tasks) > overdue_count:
        lines.append(f"📋 Today ({len(tasks) - overdue_count})")
        for task in visible[overdue_count:]:
            when = task.due_time if task.due_time and task.due_time != "00:00" else "•"
            lines.append(f"{when}  {task.title}")
    if len(tasks) > len(visible):
        lines.append(f"+ {len(tasks) - len(visible)} more in Isaac")
    return "\n".join(lines)

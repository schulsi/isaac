"""Garden reminders follow the planting date, including succession plantings."""
from datetime import datetime, time, timedelta, timezone

from loguru import logger
from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import lazyload

import notifications
import ntfy_client
from config import settings
from models.database import async_session
from models.garden import BedPlanting, GardenBed, GardenDelivery, PlantingEvent
from models.weather import WeatherReading
from services.email import EmailService
from services.weather import DWDForecastService
from services.seed_batches import PROMPTS, advice, batch_actions, forecast_low, local_now


def due_actions(start, plan, completed, now):
    """Use local calendar days so a DST change doesn't shift the reminder hour."""
    for day in (now.date() - timedelta(days=1), now.date()):
        age = (day - start).days
        harvest = plan["harvest_days"]
        if age < 0 or (harvest and age > harvest):
            continue
        clock = plan["care_time"] if age else plan["planting_time"]
        due = datetime.combine(day, time.fromisoformat(clock), now.tzinfo)
        if not 0 <= now.timestamp() - due.timestamp() < 15 * 60:
            continue
        if age == 0:
            if plan["remind_planting"] and not completed:
                yield "plant", due
        elif age == harvest:
            yield "harvest", due
        else:
            for action in ("water", "fertilize"):
                interval = plan[f"{action}_days"]
                if interval and age % interval == 0:
                    yield action, due


async def rainfall_mm(db, start, due, plan):
    previous = due - timedelta(days=plan["water_days"])
    if previous.date() == start:
        previous = datetime.combine(start, time.fromisoformat(plan["planting_time"]), due.tzinfo)
    # Station readings are stored in server-local naive time. Sum increases
    # in the daily counter, excluding rain before the previous watering.
    rows = (await db.execute(
        select(WeatherReading.reading_time, WeatherReading.rain_daily)
        .where(WeatherReading.reading_time >= previous.astimezone().replace(tzinfo=None),
               WeatherReading.reading_time <= due.astimezone().replace(tzinfo=None),
               WeatherReading.rain_daily.is_not(None))
        .order_by(WeatherReading.reading_time)
    )).all()
    if rows:
        last_day, last, total = previous.date(), None, 0
        for stamp, value in rows:
            day = stamp.astimezone(due.tzinfo).date()
            if day != last_day:
                last = 0
            if last is not None:
                total += max(0, value - last)
            last_day, last = day, value
        return total * 25.4

    # Without a station, use only today's elapsed DWD ICON precipitation.
    try:
        observation = await DWDForecastService().get_current_observation()
        if observation and datetime.fromisoformat(observation["timestamp"]).astimezone(due.tzinfo).date() == due.date():
            return (observation.get("rain_today") or 0) * 25.4
    except Exception as exc:
        logger.warning("Garden rainfall unavailable ({})", type(exc).__name__)
    return 0


async def claim(db, item, action, day, channel, now):
    # Only an explicit failure reopens the claim. Another scheduler process
    # cannot send a duplicate while the first one is awaiting the provider.
    claim_time = now.astimezone(timezone.utc).replace(tzinfo=None)
    stmt = insert(GardenDelivery).values(
        source=item.__tablename__, planting_id=item.id, action=action, channel=channel, due=day,
    ).on_conflict_do_update(
        set_={"due": day, "retry_at": None},
        where=(GardenDelivery.due < day) | (
            (GardenDelivery.due == day) & (GardenDelivery.retry_at <= claim_time)
        ),
    )
    result = await db.execute(stmt)
    await db.commit()
    return result.rowcount == 1


async def send_garden_reminders(db, now):
    # Load crop and bed details only when a reminder is due.
    rows = (await db.scalars(select(PlantingEvent).options(lazyload("*")).where(
        PlantingEvent.is_active, PlantingEvent.care_plan.is_not(None),
        PlantingEvent.start_date <= now.date(),
    ))).all()
    rows.extend((await db.scalars(select(BedPlanting).join(GardenBed).options(
        lazyload("*")
    ).where(GardenBed.is_active, BedPlanting.is_active, BedPlanting.care_plan.is_not(None),
            BedPlanting.planted_date <= now.date()))).all())
    if not rows:
        return
    enabled = (await notifications.task_channels(db))["notify_plant_care"] & {"ntfy", "email"}
    prefs = await notifications.preferences(db, "email_recipients", "garden_last_frost_date")
    recipients = prefs["email_recipients"]
    frost = prefs["garden_last_frost_date"] or "05/15"
    weather_checked = False
    low = None
    if not recipients:
        enabled.discard("email")
    if not settings.ntfy_topic.strip():
        enabled.discard("ntfy")
    mail = None
    for item in rows:
        plan = item.care_plan
        channels = enabled if plan["channel"] == "default" else enabled & {plan["channel"]}
        if not channels:
            continue
        event = isinstance(item, PlantingEvent)
        if not event and item.occupied_until and now.date() > item.occupied_until:
            continue
        start = item.start_date if event else item.planted_date
        batch = item.batch if event else None
        if batch:
            start = datetime.fromisoformat(batch.get("care_since", batch["since"])).date()
            actions = list(batch_actions(batch, plan, now, frost))
        else:
            actions = list(due_actions(start, plan, event and item.is_completed, now))
        if not actions:
            continue
        attributes = ["seed" if item.seed_id else "plant"]
        if not event:
            attributes.append("bed")
        await db.refresh(item, attribute_names=attributes)
        crop = item.seed if item.seed_id else item.plant
        if not crop:
            continue
        name = crop.name
        if batch:
            name += f" #{item.id} · {batch['location']}"
        elif not event:
            name += f" · {item.bed.name}"
        elif item.succession_number:
            name += f" (#{item.succession_number})"
        labels = {
            "plant": item.activity_type.replace("_", " ").capitalize() if event else "Plant",
            "water": "Check soil and water if needed",
            "fertilize": "Fertilize",
            "harvest": "Check harvest readiness",
        }
        if batch:
            labels.update(PROMPTS, take_out="Check conditions for outdoor hardening",
                          bring_in="Bring seedlings indoors", cold="Protect outdoor plants")
        for action, due in actions:
            details = ""
            if batch and action in ("take_out", "bring_in", "cold", "hardening", "growing"):
                if not weather_checked:
                    low = await forecast_low()
                    weather_checked = True
                if action == "cold" and (low is None or low > max(0, batch["min_c"])):
                    continue
                details += "\n" + advice(batch, due.date(), frost, low)
                if low is not None:
                    details += f" Forecast low: {low:.1f} °C."
            skip = None
            for channel in sorted(channels, reverse=True):
                if not await claim(db, item, action, due.date(), channel, now):
                    continue
                if action == "water" and plan["rain_mm"]:
                    if skip is None:
                        skip = await rainfall_mm(db, start, due, plan) >= plan["rain_mm"]
                    if skip:
                        continue
                try:
                    if channel == "ntfy":
                        icon = {
                            "water": "💧", "fertilize": "🌿", "harvest": "🧺", "outdoor": "🧺",
                            "harvesting": "🧺", "cold": "❄️", "take_out": "☀️", "bring_in": "🏠",
                        }.get(action, "🌱")
                        sent = await ntfy_client.publish(
                            f"{icon} Garden · Isaac",
                            f"{name}\n{labels[action]}\n🕒 {due:%d.%m.%Y · %H:%M}{details}",
                        )
                    else:
                        if mail is None:
                            mail = await EmailService.get_configured_service(db)
                        message = f"{labels[action]} — {name} ({due:%d.%m.%Y %H:%M}){details}"
                        sent = await mail.send_email("Garden reminder", message, to=recipients)
                except Exception as exc:
                    logger.warning("Garden {} delivery failed ({})", channel, type(exc).__name__)
                    sent = False
                if not sent:
                    retry = now.astimezone(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5)
                    await db.execute(update(GardenDelivery).where(
                        GardenDelivery.source == item.__tablename__,
                        GardenDelivery.planting_id == item.id,
                        GardenDelivery.action == action,
                        GardenDelivery.channel == channel,
                        GardenDelivery.due == due.date(),
                    ).values(retry_at=retry))
                    await db.commit()


async def check_garden_reminders():
    if settings.is_dev_instance:
        return
    async with async_session() as db:
        await send_garden_reminders(db, await local_now(db))

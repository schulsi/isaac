"""Calendar and weather advice for manually confirmed indoor starts."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from loguru import logger

import notifications
from config import settings
from services.weather import DWDForecastService

STAGES = ("planned", "sown", "germinated", "pricked", "growing", "hardening", "outdoor", "harvesting", "finished")
LABELS = dict(zip(STAGES, (
    "Planned", "Sown indoors", "Germinated", "Pricked out", "Growing indoors",
    "Hardening off", "Planted outdoors", "Harvesting", "Finished",
)))
PROMPTS = {
    "planned": "Sow indoors", "sown": "Check for germination",
    "germinated": "Check if seedlings are ready to prick out",
    "pricked": "Check growth after potting up", "growing": "Check readiness for hardening off",
    "hardening": "Check readiness for planting outdoors", "outdoor": "Check harvest readiness",
    "harvesting": "Check for another harvest",
}


async def local_now(db):
    prefs = await notifications.preferences(db, "timezone")
    try:
        tz = ZoneInfo(prefs["timezone"] or settings.timezone)
    except (ValueError, ZoneInfoNotFoundError):
        tz = ZoneInfo(settings.timezone)
    return datetime.now(tz)


def frost_date(value, year):
    try:
        month, day = map(int, value.split("/"))
        return date(year, month, day)
    except (ValueError, AttributeError):
        return date(year, 5, 15)


def target_date(batch, last_frost):
    """The suggested date follows actual progress. It never advances a stage."""
    since = date.fromisoformat(batch["since"])
    stage = batch["stage"]
    if stage == "planned":
        return since
    if stage == "finished":
        return None
    if stage in ("growing", "hardening"):
        target = date.fromisoformat(batch["outdoor_date"])
        if batch["sensitive"]:
            target = max(target, frost_date(last_frost, target.year) + timedelta(days=1))
        interval = timedelta(days=batch["hardening_days"])
        if stage == "growing":
            return max(since, target - interval)
        return max(since + interval, target)
    if stage == "outdoor":
        anchor = since if batch["maturity_from"] == "outdoor" else date.fromisoformat(batch["sown_on"])
        return max(since, anchor + timedelta(days=batch["maturity_days"]))
    if stage == "harvesting":
        since = date.fromisoformat(batch.get("last_pick", batch["since"]))
    days = {"sown": batch["germination_days"], "germinated": batch["prick_days"],
            "pricked": 1, "harvesting": batch["harvest_interval"]}
    return since + timedelta(days=days[stage])


async def forecast_low():
    try:
        hourly = await DWDForecastService().get_hourly_forecast()
        lows = [row["temperature"] for row in hourly or [] if row.get("temperature") is not None]
        if lows:
            return round((min(lows) - 32) / 1.8, 1)
    except Exception as exc:
        logger.warning("Seedling forecast unavailable ({})", type(exc).__name__)
    return None


def advice(batch, today, last_frost, low):
    if low is not None and low <= 0:
        return "Frost risk. Keep seedlings inside or protect outdoor plants."
    if batch["sensitive"] and today <= frost_date(last_frost, today.year):
        return "Last frost date has not passed. Delay planting outside."
    if low is None:
        return "Forecast unavailable. Check outdoor temperatures before moving plants."
    if low < batch["min_c"]:
        return "Below the selected minimum. Keep seedlings inside or protect outdoor plants."
    return "Forecast above the selected minimum. Check local conditions."


def batch_actions(batch, plan, now, last_frost):
    stage = batch["stage"]
    if stage == "finished":
        return
    target = target_date(batch, last_frost)
    since = date.fromisoformat(batch["since"])
    care_since = date.fromisoformat(batch.get("care_since", batch["since"]))
    for day in (now.date() - timedelta(days=1), now.date()):
        if day < since:
            continue
        def at(clock, day=day):
            return datetime.combine(day, time.fromisoformat(clock), now.tzinfo)

        def ready(moment):
            return 0 <= now.timestamp() - moment.timestamp() < 900

        due = at(plan["planting_time"] if stage == "planned" else plan["care_time"])
        if ready(due):
            if day >= target and (stage != "harvesting" or (day - target).days % batch["harvest_interval"] == 0):
                yield stage, due
            if stage != "planned" and day > care_since:
                for action in ("water", "fertilize"):
                    interval = plan[action + "_days"]
                    if interval and (day - care_since).days % interval == 0:
                        yield action, due
            if stage == "hardening":
                yield "take_out", due
        if stage in ("hardening", "outdoor", "harvesting"):
            evening = at(batch["return_time"])
            if ready(evening):
                yield "bring_in" if stage == "hardening" else "cold", evening

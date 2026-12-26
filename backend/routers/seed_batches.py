"""Indoor seed batches share one planner event, plant record and care schedule."""
from datetime import date, datetime, time, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

import notifications
from models.database import get_db
from models.garden import BedPlanting, JournalEntry, PlantingEvent
from models.plants import Plant
from models.seeds import Seed
from services.bed_planning import allocate_batch
from services.permissions import require_view, require_create, require_edit
from services.seed_batches import STAGES, LABELS, PROMPTS, advice, forecast_low, local_now, target_date

router = APIRouter(prefix="/batches")
CLOCK = r"^(?:[01]\d|2[0-3]):[0-5]\d$"


class BatchSettings(BaseModel):
    reservation_bed_id: Optional[int] = Field(None, gt=0)
    reserve_count: Optional[int] = Field(None, ge=1, le=10000)
    bed_until: Optional[date] = None
    location: str = Field(min_length=1, max_length=150)
    outdoor_date: date
    planting_time: str = Field("10:00", pattern=CLOCK)
    care_time: str = Field("08:00", pattern=CLOCK)
    return_time: str = Field("18:00", pattern=CLOCK)
    water_days: Optional[int] = Field(1, ge=1, le=365)
    fertilize_days: Optional[int] = Field(None, ge=1, le=365)
    rain_mm: Optional[float] = Field(None, gt=0, le=500)
    germination_days: int = Field(7, ge=1, le=730)
    prick_days: int = Field(14, ge=1, le=365)
    hardening_days: int = Field(10, ge=1, le=90)
    maturity_days: int = Field(75, ge=1, le=3650)
    maturity_from: Literal["sown", "outdoor"] = "sown"
    harvest_interval: int = Field(3, ge=1, le=365)
    min_c: float = Field(5, ge=-30, le=45)
    channel: Literal["default", "ntfy", "email", "off"] = "default"


class BatchCreate(BatchSettings):
    seed_id: int
    start_date: date
    count: int = Field(ge=1, le=10000)
    event_id: Optional[int] = None


class BatchChange(BatchSettings):
    first_cell: Optional[tuple[int, int]] = None
    revision: int
    action: Literal["advance", "edit", "pick", "finish"]
    when: date
    count: int = Field(ge=0, le=10000)
    bed_id: Optional[int] = None
    note: str = Field("", max_length=1000)


def apply_settings(event, batch, data):
    values = data.model_dump(mode="json", include=set(BatchSettings.model_fields))
    if batch["stage"] not in ("outdoor", "harvesting") or not values["water_days"]:
        values["rain_mm"] = None
    if batch["stage"] == "hardening" and data.return_time <= data.care_time:
        raise HTTPException(422, "Bring-in time must be after the morning check.")
    batch.update(values)
    event.care_plan = {
        **{key: values[key] for key in ("planting_time", "care_time", "water_days",
                                        "fertilize_days", "rain_mm", "channel")},
        "remind_planting": True, "harvest_days": None,
    } if batch["stage"] != "finished" else None
    event.batch = batch
    event.batch_revision = (event.batch_revision or 0) + 1


def serialize(event, frost, low, today):
    batch = event.batch
    stage = batch["stage"]
    return {
        **batch, "id": event.id, "revision": event.batch_revision, "seed_id": event.seed_id,
        "spacing": event.seed.spacing, "row_spacing": event.seed.row_spacing,
        "name": event.seed.name, "variety": event.seed.variety, "plant_id": event.plant_id,
        "start_date": event.start_date, "label": LABELS[stage], "prompt": PROMPTS.get(stage),
        "target": target_date(batch, frost),
        "advice": advice(batch, today, frost, low) if stage in ("growing", "hardening", "outdoor", "harvesting") else None,
    }


@router.get("/")
async def list_batches(db: AsyncSession = Depends(get_db), user=Depends(require_view("plants"))):
    events = (await db.scalars(select(PlantingEvent).where(
        PlantingEvent.is_active, PlantingEvent.batch.is_not(None)
    ).order_by(PlantingEvent.id.desc()))).all()
    prefs = await notifications.preferences(db, "garden_last_frost_date")
    frost = prefs["garden_last_frost_date"] or "05/15"
    today = (await local_now(db)).date()
    low = await forecast_low() if any(e.batch["stage"] in ("growing", "hardening", "outdoor", "harvesting")
                                      for e in events) else None
    return {"last_frost": frost, "low": low, "today": today,
            "batches": [serialize(e, frost, low, today) for e in events]}


@router.post("/")
async def create_batch(data: BatchCreate, db: AsyncSession = Depends(get_db), user=Depends(require_create("plants"))):
    seed = await db.get(Seed, data.seed_id)
    if not seed or not seed.is_active:
        raise HTTPException(404, "Seed not found.")
    if data.outdoor_date <= data.start_date:
        raise HTTPException(422, "Choose an outdoor date after sowing.")
    if data.event_id:
        event = await db.get(PlantingEvent, data.event_id)
        if (not event or not event.is_active or event.batch or event.seed_id != seed.id
                or event.activity_type != "start_indoors" or event.plant_id or event.is_completed):
            raise HTTPException(409, "Choose an uncompleted indoor start without a batch.")
    else:
        event = PlantingEvent(seed_id=seed.id, activity_type="start_indoors")
        db.add(event)
    event.start_date = data.start_date
    batch = {"stage": "planned", "since": data.start_date.isoformat(), "count": data.count,
             "planned_count": data.count, "sensitive": bool(seed.frost_sensitive), "history": []}
    await sync_reservation(db, event, batch, data)
    apply_settings(event, batch, data)
    await db.commit()
    return {"id": event.id}


async def sync_reservation(db, event, batch, data):
    if batch["stage"] in ("outdoor", "harvesting", "finished"):
        return
    if not data.reservation_bed_id:
        data.reserve_count = None
        data.bed_until = None
        if not batch.get("reservation_bed_id"):
            return
    count = min(batch["count"], data.reserve_count or batch["count"])
    if data.reserve_count:
        data.reserve_count = count
    await allocate_batch(db, event, data.reservation_bed_id, count, data.outdoor_date,
                         data.bed_until, reserved=True, first_cell=getattr(data, "first_cell", None))


async def place_in_bed(db, event, batch, data):
    bed_id = data.bed_id or batch.get("reservation_bed_id")
    if not bed_id:
        raise HTTPException(422, "Choose an active garden bed.")
    anchor = data.when if data.maturity_from == "outdoor" else date.fromisoformat(batch["sown_on"])
    data.location = await allocate_batch(
        db, event, bed_id, data.count, data.when, data.bed_until, reserved=False,
        harvest=max(data.when, anchor + timedelta(days=data.maturity_days)))
    batch.update(bed_id=bed_id, planted_count=data.count)
    data.reservation_bed_id = data.reserve_count = None


@router.patch("/{batch_id}/")
async def change_batch(batch_id: int, data: BatchChange, db: AsyncSession = Depends(get_db),
                       user=Depends(require_edit("plants"))):
    # Claim the revision before allocating grid positions or adding journal entries.
    result = await db.execute(update(PlantingEvent).where(
        PlantingEvent.id == batch_id, PlantingEvent.is_active, PlantingEvent.batch.is_not(None),
        PlantingEvent.batch_revision == data.revision,
    ).values(updated_at=datetime.utcnow()))
    if not result.rowcount:
        raise HTTPException(409, "This batch changed. Reload before continuing.")
    event = await db.get(PlantingEvent, batch_id, populate_existing=True)
    batch = dict(event.batch)
    previous = batch["stage"]
    if data.first_cell is not None and (
        data.action != "edit" or not data.reservation_bed_id or batch.get("reservation_bed_id")
        or previous in ("outdoor", "harvesting", "finished")
    ):
        raise HTTPException(409, "Choose an indoor batch without an existing reservation.")
    if previous == "finished":
        raise HTTPException(409, "This batch has ended.")
    if data.action == "pick" and previous != "harvesting":
        raise HTTPException(422, "Harvesting has not started yet.")
    if data.action == "advance" and previous == "harvesting":
        raise HTTPException(422, "Record another harvest or finish this batch.")
    stage = STAGES[STAGES.index(previous) + 1] if data.action == "advance" else previous
    if data.action == "finish":
        stage = "finished"
    if data.action != "edit":
        if data.when > (await local_now(db)).date():
            raise HTTPException(422, "Confirm a stage only after it happens.")
        if previous != "planned" and data.when < date.fromisoformat(batch.get("last_pick", batch["since"])):
            raise HTTPException(422, "Date precedes the last recorded step.")
    if previous == "planned" and data.action == "edit":
        batch["planned_count"] = batch["count"] = data.count
    if stage != "finished" and (data.count < 1 or data.count > batch["count"]):
        raise HTTPException(422, "Count must be positive and cannot exceed the previous count.")
    if (data.action == "edit" and previous != "planned") or previous in ("outdoor", "harvesting") or stage == "finished":
        data.count = batch["count"]
    if previous in ("outdoor", "harvesting"):
        data.location = batch["location"]
    if stage == "planned":
        if data.when >= data.outdoor_date:
            raise HTTPException(422, "Choose an outdoor date after sowing.")
        event.start_date = data.when
        batch["since"] = data.when.isoformat()
    plant = event.plant
    if data.action != "edit":
        if data.action == "pick":
            batch["last_pick"] = data.when.isoformat()
        else:
            batch.update(stage=stage, since=data.when.isoformat(), count=data.count)
            if stage != "harvesting":
                batch["care_since"] = data.when.isoformat()
        stamp = datetime.combine(data.when, time.min)
        if stage == "sown":
            seed = event.seed
            plant = Plant(name=seed.name, seed_id=seed.id, variety=seed.variety, latin_name=seed.latin_name,
                          date_sown=stamp, date_planted=stamp, frost_sensitive=seed.frost_sensitive,
                          notes=f"Indoor batch #{event.id}")
            db.add(plant)
            await db.flush()
            event.plant_id = plant.id
            batch["planned_on"] = event.start_date.isoformat()
            event.start_date = data.when
            event.is_completed, event.completed_at = True, stamp
            batch.update(sown_on=data.when.isoformat(), sown_count=data.count)
        elif stage == "germinated":
            batch["germinated_count"] = data.count
            plant.date_germinated = stamp
        elif stage == "outdoor":
            batch["transplanted_on"] = data.when.isoformat()
            await place_in_bed(db, event, batch, data)
            plant.date_transplanted = stamp
        elif stage == "finished":
            event.is_completed = True
            event.completed_at = event.completed_at or stamp
            if plant:
                plant.is_active = False
            if previous in ("outdoor", "harvesting"):
                await db.execute(update(BedPlanting).where(BedPlanting.batch_id == batch_id).values(
                    is_active=False, occupied_until=data.when))
            else:
                await allocate_batch(db, event, None, 0, None, None, reserved=True)
            data.reservation_bed_id = data.reserve_count = None
        if plant:
            plant.growth_stage = {"sown": "seed", "germinated": "seedling", "pricked": "seedling",
                                  "growing": "vegetative", "hardening": "vegetative", "outdoor": "transplanted",
                                  "harvesting": "harvesting", "finished": "dormant"}[stage]
        title = "Harvest recorded" if data.action == "pick" else LABELS[stage]
        record = {"date": data.when.isoformat(), "label": title, "count": data.count,
                  "location": data.location, "note": data.note}
        batch["history"] = [*batch["history"], record]
        db.add(JournalEntry(entry_date=data.when, seed_id=event.seed_id, plant_id=event.plant_id,
                            title=f"{event.seed.name} #{batch_id} · {title}",
                            content=f"{data.count} · {data.location}\n{data.note}".strip(),
                            tags=f"batch-{batch_id},{stage}"))
    if plant:
        plant.location = data.location
    if stage in ("outdoor", "harvesting") and previous in ("outdoor", "harvesting"):
        planted = date.fromisoformat(batch["transplanted_on"])
        anchor = planted if data.maturity_from == "outdoor" else date.fromisoformat(batch["sown_on"])
        await allocate_batch(db, event, batch["bed_id"], batch["count"], planted, data.bed_until,
                             reserved=False, harvest=max(planted, anchor + timedelta(days=data.maturity_days)))
    await sync_reservation(db, event, batch, data)
    apply_settings(event, batch, data)
    await db.commit()
    return {"id": batch_id, "stage": stage}

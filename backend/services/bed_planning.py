"""One occupancy rule for the map, manual plantings and indoor batches."""
from datetime import date
from itertools import chain, islice

from fastapi import HTTPException
from sqlalchemy import select, update

from models.garden import BedPlanting, GardenBed


def dimensions(bed):
    if bed.layout_cm:
        return bed.layout_cm
    # Older square grids used plant spacing on both axes.
    spacing = bed.plant_spacing_inches or 12
    row = bed.row_spacing_inches if bed.spacing_type == "row" else spacing
    return dict(width=round(bed.width_inches * 2.54, 2), length=round(bed.length_inches * 2.54, 2),
                column=round(spacing * 2.54, 2), row=round((row or spacing) * 2.54, 2))


def grid(bed):
    d = dimensions(bed)
    return (max(1, round(d["length"] * 100) // round(d["row"] * 100)),
            max(1, round(d["width"] * 100) // round(d["column"] * 100)))


async def lock_bed(db, bed_id):
    # SQLite ignores FOR UPDATE. Acquire its writer lock before checking free slots.
    result = await db.execute(update(GardenBed).where(
        GardenBed.id == bed_id, GardenBed.is_active
    ).values(id=GardenBed.id))
    if not result.rowcount:
        raise HTTPException(404, "Garden bed not found")


def check_cell(bed, row, col):
    rows, cols = grid(bed)
    if not (0 <= row < rows and 0 <= col < cols):
        raise HTTPException(409, "This layout would put a planting outside the bed.")


def overlaps(p, start, end):
    return ((p.planted_date or date.min) <= (end or date.max)
            and (start or date.min) <= (p.occupied_until or date.max))


def check_placement(bed, row, col, start, end, exclude=None):
    check_cell(bed, row, col)
    if end and (not start or end < start):
        raise HTTPException(422, "Choose an end date on or after planting.")
    if any(p.is_active and p.id != exclude and (p.grid_row, p.grid_col) == (row, col)
           and overlaps(p, start, end) for p in bed.plantings):
        raise HTTPException(409, "This cell is occupied during the selected dates. Choose a free cell or change the dates.")


async def allocate_batch(db, event, bed_id, count, start, end, *, reserved, harvest=None, first_cell=None):
    """Reuse exact reserved positions first, even after a manual move."""
    await db.flush()
    previous = (await db.scalars(select(BedPlanting).where(
        BedPlanting.batch_id == event.id, BedPlanting.is_active
    ).order_by(BedPlanting.id))).all()
    if not bed_id:
        for p in previous:
            await db.delete(p)
        return
    if end and end < start:
        raise HTTPException(422, "The bed end date precedes the outdoor date.")
    await lock_bed(db, bed_id)
    bed = await db.get(GardenBed, bed_id, populate_existing=True)
    rows, cols = grid(bed)
    taken = {(p.grid_row, p.grid_col) for p in bed.plantings
             if p.is_active and p.batch_id != event.id and overlaps(p, start, end)}
    preferred = [(p.grid_row, p.grid_col) for p in previous if p.bed_id == bed_id][:count]
    if first_cell is not None:
        check_cell(bed, *first_cell)
        preferred = [first_cell]
    if taken.intersection(preferred):
        raise HTTPException(409, "A reserved cell is unavailable on these dates. Move the reservation or change dates.")
    taken.update(preferred)
    free = ((r, c) for r in range(rows) for c in range(cols) if (r, c) not in taken)
    slots = list(islice(chain(preferred, free), count))
    if len(slots) < count:
        raise HTTPException(409, f"Only {len(slots)} free spaces in this bed for these dates.")
    for i, (row, col) in enumerate(slots):
        p = previous[i] if i < len(previous) else BedPlanting(batch_id=event.id, seed_id=event.seed_id)
        p.bed_id, p.grid_row, p.grid_col = bed.id, row, col
        p.plant_id, p.reserved = event.plant_id, reserved
        p.planted_date, p.occupied_until, p.expected_harvest_date = start, end, harvest
        db.add(p)
    for p in previous[count:]:
        await db.delete(p)
    return bed.name

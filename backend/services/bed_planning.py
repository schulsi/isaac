"""One occupancy rule for the map, manual plantings and indoor batches."""
from datetime import date
from math import ceil, sqrt
import re

from fastapi import HTTPException
from sqlalchemy import select, update

from models.garden import BedPlanting, GardenBed
from models.seeds import Seed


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
    # Coordinates always identify a planting row and a position along it.
    across, along = d["length"], d["width"]
    if (bed.bed_type == "row" or bed.spacing_type == "row") and d.get("row_direction") == "vertical":
        across, along = along, across
    return (max(1, round(across * 100) // round(d["row"] * 100)),
            max(1, round(along * 100) // round(d["column"] * 100)))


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


def distance_cm(text):
    """Minimum of a catalogue range. Never guess units for free text."""
    match = re.match(
        r'^\s*(\d+(?:[.,]\d+)?)(?:\s*[-–—]\s*\d+(?:[.,]\d+)?)?\s*'
        r'(cm|mm|inch|in\b|"|″|m\b|feet|foot|ft\b|\x27)', text or "", re.I)
    if not match:
        return 0
    unit = match[2].lower()
    scale = {"cm": 1, "mm": .1, "m": 100, "feet": 30.48, "foot": 30.48,
             "ft": 30.48, "'": 30.48}.get(unit, 2.54)
    return float(match[1].replace(",", ".")) * scale


def spacing_slots(bed, seed, others, preferred, count):
    """Mark unavailable spans in each row, then fill remaining cells in row order."""
    rows, cols = grid(bed)
    d = dimensions(bed)
    row_mode = bed.bed_type == "row" or bed.spacing_type == "row"
    minimum = distance_cm(seed.spacing)
    between = distance_cm(seed.row_spacing) if row_mode else 0
    blocked = bytearray(rows * cols)

    def mark(r, c, spacing, row_gap):
        radius = max(minimum, spacing)
        gap = max(between, row_gap) if row_mode else 0
        reach = ceil(max(radius, gap) / d["row"])
        for y in range(max(0, r - reach), min(rows, r + reach + 1)):
            dy = abs(y - r) * d["row"]
            if y != r and dy + 1e-8 < gap:
                left, right = 0, cols
            elif y == r or dy + 1e-8 < radius:
                width = max(0, ceil((sqrt(max(0, radius**2 - dy**2)) - 1e-8) / d["column"]) - 1)
                left, right = max(0, c - width), min(cols, c + width + 1)
            else:
                continue
            blocked[y * cols + left:y * cols + right] = b"\1" * (right - left)

    for p in others:
        spacing = p.seed.spacing if p.seed else p.plant.plant_spacing if p.plant else None
        mark(p.grid_row, p.grid_col, p.spacing_cm or distance_cm(spacing),
             distance_cm(p.seed.row_spacing) if p.seed else 0)
    slots = []
    for r, c in preferred:
        if blocked[r * cols + c]:
            raise HTTPException(409, "Selected place conflicts with plant or row spacing. Move it or change dates.")
        slots.append((r, c))
        mark(r, c, minimum, between)
    for i in range(len(blocked)):
        if len(slots) >= count:
            break
        if not blocked[i]:
            r, c = divmod(i, cols)
            slots.append((r, c))
            mark(r, c, minimum, between)
    return slots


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
    others = [p for p in bed.plantings
              if p.is_active and p.batch_id != event.id and overlaps(p, start, end)]
    preferred = [(p.grid_row, p.grid_col) for p in previous if p.bed_id == bed_id][:count]
    if first_cell is not None:
        check_cell(bed, *first_cell)
        preferred = [first_cell]
    if {(p.grid_row, p.grid_col) for p in others}.intersection(preferred):
        raise HTTPException(409, "A reserved cell is unavailable on these dates. Move the reservation or change dates.")
    # Keep manual adjustments during routine care. Validate again at transplant.
    maintaining = (previous and len(preferred) == count and previous[0].reserved == reserved
                   and previous[0].planted_date == start and previous[0].occupied_until == end)
    if maintaining:
        slots = preferred
    else:
        seed = await db.get(Seed, event.seed_id)
        slots = spacing_slots(bed, seed, others, preferred, count)
    if len(slots) < count:
        raise HTTPException(409, f"Only {len(slots)} places fit with these dates and spacing.")
    for i, (row, col) in enumerate(slots):
        p = previous[i] if i < len(previous) else BedPlanting(batch_id=event.id, seed_id=event.seed_id)
        p.bed_id, p.grid_row, p.grid_col = bed.id, row, col
        p.plant_id, p.reserved = event.plant_id, reserved
        p.planted_date, p.occupied_until, p.expected_harvest_date = start, end, harvest
        db.add(p)
    for p in previous[count:]:
        await db.delete(p)
    return bed.name

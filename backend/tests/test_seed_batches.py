from datetime import datetime, date
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from config import settings
from models import Base, Seed, GardenBed, BedPlanting, JournalEntry, Plant, PlantingEvent
from routers import garden, seed_batches as api
from services.garden_reminders import send_garden_reminders
from services.seed_batches import batch_actions


class SeedBatchTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)
        self.now = datetime(2027, 9, 20, tzinfo=ZoneInfo("Europe/Berlin"))
        self.enterContext(patch.object(api, "local_now", return_value=self.now))
        self.enterContext(patch.object(api, "forecast_low", return_value=-1))
        self.enterContext(patch.object(settings, "ntfy_topic", "test"))
        self.push = self.enterContext(patch("ntfy_client.publish", return_value=True))
        self.enterContext(patch("services.garden_reminders.forecast_low", return_value=-1))
        async with self.sessions() as db:
            db.add_all([Seed(name="Tomato", variety="Roma"), GardenBed(name="South", length_inches=24, width_inches=24)])
            await db.commit()
            self.form = dict(seed_id=1, start_date="2027-02-01", count=8, outdoor_date="2027-05-01",
                             location="Indoor", channel="ntfy", rain_mm=5, maturity_from="outdoor")
            await api.create_batch(api.BatchCreate(**self.form), db)

    async def read(self):
        async with self.sessions() as db:
            return (await api.list_batches(db))["batches"][0]

    async def change(self, when, **overrides):
        values = {**await self.read(), "action": "advance", "when": when, **overrides}
        async with self.sessions() as db:
            return await api.change_batch(1, api.BatchChange(**values), db)

    async def harden(self):
        await self.change("2027-02-03")
        await self.change("2027-02-10", count=6)
        await self.change("2027-03-01", location="Pots")
        await self.change("2027-03-05")
        self.assertEqual((await self.read())["target"], date(2027, 5, 6))
        await self.change("2027-05-10")

    async def test_vertical_rows_use_length_and_protect_reservations(self):
        layout = dict(width=120, length=240, row=60, column=30, row_direction="vertical")
        async with self.sessions() as db:
            bed = await garden.update_garden_bed(1, garden.GardenBedUpdate(
                bed_type="row", layout_cm=layout), db)
            self.assertEqual((bed["rows"], bed["cols"]), (2, 8))
        await self.change("2027-02-01", action="edit", reservation_bed_id=1, reserve_count=8)
        async with self.sessions() as db:
            bed = await db.get(GardenBed, 1)
            self.assertEqual(bed.layout_cm["row_direction"], "vertical")
            self.assertEqual({(p.grid_row, p.grid_col) for p in bed.plantings}, {(0, i) for i in range(8)})
            layout["row_direction"] = "horizontal"
            with self.assertRaises(HTTPException):
                await garden.update_garden_bed(1, garden.GardenBedUpdate(layout_cm=layout), db)

    async def test_row_spacing_reservation_and_transplant(self):
        async with self.sessions() as db:
            seed = await db.get(Seed, 1)
            seed.spacing, seed.row_spacing = "30–40 cm", "0,6 m"
            bed = await db.get(GardenBed, 1)
            bed.bed_type = "row"
            bed.layout_cm = dict(width=60, length=90, row=30, column=10)
            await db.commit()
        await self.harden()
        with self.assertRaisesRegex(HTTPException, "Only 4"):
            await self.change("2027-05-10", action="edit", reservation_bed_id=1, reserve_count=5)
        await self.change("2027-05-10", action="edit", reservation_bed_id=1, reserve_count=4)
        await self.change("2027-05-20", count=4, bed_id=1)
        async with self.sessions() as db:
            cells = (await db.scalars(select(BedPlanting))).all()
            self.assertEqual({(p.grid_row, p.grid_col) for p in cells}, {(0, 0), (0, 3), (2, 0), (2, 3)})
            self.assertFalse(any(p.reserved for p in cells))

    async def test_mixed_spacing_blocks_anchor(self):
        async with self.sessions() as db:
            db.add(BedPlanting(bed_id=1, seed_id=1, grid_row=0, grid_col=0, spacing_cm=40))
            await db.commit()
        with self.assertRaisesRegex(HTTPException, "spacing"):
            await self.change("2027-02-01", action="edit", reservation_bed_id=1,
                              reserve_count=1, first_cell=(0, 1))
        await self.change("2027-02-01", action="edit", reservation_bed_id=1,
                          reserve_count=1, first_cell=(1, 1))

    async def test_harden_transplant_harvest_finish(self):
        await self.harden()
        batch = await self.read()
        self.assertEqual(batch["target"], date(2027, 5, 20))
        self.assertIn("Frost", batch["advice"])
        self.assertIsNone(batch["rain_mm"])
        with self.assertRaises(HTTPException):
            await self.change("2027-05-20", count=5, bed_id=1)
        self.assertEqual((await self.read())["stage"], "hardening")
        await self.change("2027-05-20", count=3, bed_id=1, rain_mm=5, water_days=2)
        b = await self.read()
        self.assertEqual((b["sown_count"], b["germinated_count"], b["planted_count"]), (8, 6, 3))
        self.assertEqual(b["location"], "South")
        self.assertEqual(b["rain_mm"], 5)
        async with self.sessions() as db:
            plants = (await db.scalars(select(Plant))).all()
            self.assertEqual(len(plants), 1)
            self.assertEqual(plants[0].date_transplanted.date(), date(2027, 5, 20))
            beds = (await db.scalars(select(BedPlanting))).all()
            self.assertEqual(len(beds), 3)
            self.assertTrue(all(bed.plant_id == b["plant_id"] and not bed.care_plan for bed in beds))
        await self.change("2027-08-03", note="First fruit")
        await self.change("2027-08-10", action="pick", note="2 kg")
        picked = await self.read()
        self.assertEqual(picked["target"], date(2027, 8, 13))
        self.assertEqual(picked["care_since"], "2027-05-20")
        due = datetime(2027, 8, 12, 8, tzinfo=self.now.tzinfo)
        actions = list(batch_actions(picked, picked, due, "05/15"))
        self.assertIn("water", [action for action, _ in actions])
        await self.change("2027-09-10", action="finish")
        self.assertEqual((await self.read())["stage"], "finished")
        async with self.sessions() as db:
            self.assertEqual(len((await db.scalars(select(JournalEntry))).all()), 9)
            self.assertIsNone(await db.scalar(select(BedPlanting).where(BedPlanting.is_active)))
            self.assertIsNone((await db.get(PlantingEvent, 1)).care_plan)

    async def test_hardening_and_cold_alerts_do_not_advance(self):
        await self.harden()
        async with self.sessions() as db:
            for hour in (8, 18, 18):
                await send_garden_reminders(db, datetime(2027, 5, 11, hour, tzinfo=self.now.tzinfo))
        messages = [call.args[1] for call in self.push.await_args_list]
        self.assertEqual(sum("Bring seedlings" in m for m in messages), 1)
        self.assertTrue(any("Frost risk" in m for m in messages))
        self.assertEqual((await self.read())["stage"], "hardening")
        await self.change("2027-05-21", count=4, bed_id=1)
        async with self.sessions() as db:
            await send_garden_reminders(db, datetime(2027, 5, 22, 18, tzinfo=self.now.tzinfo))
        self.assertIn("Protect outdoor plants", self.push.await_args.args[1])

    async def test_bad_counts_dates_and_stale_changes(self):
        with self.assertRaises(HTTPException):
            await self.change("2027-09-30")
        await self.change("2027-02-04")
        for override in ({"count": 9}, {"revision": 1}, {"when": "2027-02-03"}):
            with self.assertRaises(HTTPException):
                await self.change(**{"when": "2027-02-07", **override})
        batch = await self.read()
        self.assertEqual(batch["stage"], "sown")
        self.assertEqual(batch["target"], date(2027, 2, 11))
        self.assertEqual(len(batch["history"]), 1)

    async def test_convert_existing_without_duplicate(self):
        async with self.sessions() as db:
            event = await garden.create_planting_event(garden.PlantingEventCreate(
                seed_id=1, activity_type="start_indoors", start_date="2027-02-01"), db)
            data = api.BatchCreate(**self.form, event_id=event["id"])
            await api.create_batch(data, db)
            self.assertEqual(len((await db.scalars(select(PlantingEvent))).all()), 2)
            with self.assertRaises(HTTPException):
                await garden.complete_planting_event(event["id"], db)

    async def test_early_sowing_reschedules_and_indoor_rain_is_ignored(self):
        await self.change("2027-01-20", rain_mm=5)
        batch = await self.read()
        self.assertEqual(batch["start_date"], date(2027, 1, 20))
        self.assertIsNone(batch["rain_mm"])
        async with self.sessions() as db:
            with patch("services.garden_reminders.rainfall_mm") as rain:
                await send_garden_reminders(db, datetime(2027, 1, 21, 8, tzinfo=self.now.tzinfo))
                rain.assert_not_awaited()
        self.push.assert_awaited_once()
        self.assertIn("Check soil", self.push.await_args.args[1])

    async def test_reserve_move_and_transplant(self):
        await self.change("2027-02-01", action="edit", reservation_bed_id=1, reserve_count=2)
        async with self.sessions() as db:
            first, second = (await garden.list_garden_beds(db))[0]["plantings"]
            self.assertTrue(first["reserved"])
            await garden.update_bed_planting(1, first["id"], garden.BedPlantingUpdate(grid_row=1, grid_col=1), db)
        async with self.sessions() as db:
            with self.assertRaises(HTTPException) as error:
                await garden.add_bed_planting(1, garden.BedPlantingCreate(
                    grid_row=1, grid_col=1, seed_id=1, planted_date="2027-04-15", occupied_until="2027-05-01"), db)
            self.assertEqual(error.exception.status_code, 409)
        async with self.sessions() as db:
            await garden.add_bed_planting(1, garden.BedPlantingCreate(
                grid_row=1, grid_col=1, seed_id=1, planted_date="2027-04-15", occupied_until="2027-04-30"), db)
        await self.harden()
        await self.change("2027-05-20", count=1)
        async with self.sessions() as db:
            placement = await db.get(BedPlanting, first["id"])
            self.assertFalse(placement.reserved)
            self.assertEqual((placement.grid_row, placement.grid_col), (1, 1))
            self.assertEqual(placement.planted_date, date(2027, 5, 20))
            self.assertIsNone(await db.get(BedPlanting, second["id"]))
            self.assertIsNotNone(placement.plant_id)
        await self.change("2027-08-03", action="finish")
        async with self.sessions() as db:
            old = await db.get(BedPlanting, first["id"])
            self.assertFalse(old.is_active)
            self.assertEqual(old.occupied_until, date(2027, 8, 3))

    async def test_cancel_reservation_and_resize(self):
        await self.change("2027-02-01", action="edit", reservation_bed_id=1, reserve_count=4)
        async with self.sessions() as db:
            with self.assertRaises(HTTPException):
                await garden.update_garden_bed(1, garden.GardenBedUpdate(width_inches=12), db)
        await self.change("2027-02-01", action="edit", reservation_bed_id=None)
        async with self.sessions() as db:
            self.assertIsNone(await db.scalar(select(BedPlanting)))
            layout = dict(width=120, length=240, column=30, row=40)
            bed = await garden.update_garden_bed(1, garden.GardenBedUpdate(layout_cm=layout), db)
            self.assertEqual((bed["cols"], bed["rows"]), (4, 6))

    async def test_cell_intervals(self):
        async with self.sessions() as db:
            data = garden.BedPlantingCreate(seed_id=1, planted_date="2027-01-01", occupied_until="2027-03-31")
            await garden.add_bed_planting(1, data, db)
        async with self.sessions() as db:
            data = garden.BedPlantingCreate(seed_id=1, planted_date="2027-04-01")
            second = await garden.add_bed_planting(1, data, db)
        for changes in (dict(planted_date="2027-03-31"), dict(grid_row=2), dict(occupied_until="2027-01-01")):
            async with self.sessions() as db:
                with self.assertRaises(HTTPException):
                    await garden.update_bed_planting(1, second["id"], garden.BedPlantingUpdate(**changes), db)

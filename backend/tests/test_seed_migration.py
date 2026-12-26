from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from models.seed_migration import migrate_seed_names
from models.seeds import active_seed_name


class SeedMigrationTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        self.conn = await self.enterAsyncContext(engine.connect())
        self.sql = self.conn.exec_driver_sql
        await self.sql("PRAGMA foreign_keys=ON")

    async def legacy(self):
        await self.sql("CREATE TABLE seeds (id INTEGER PRIMARY KEY, name VARCHAR(100) NOT NULL, "
                       "is_active BOOLEAN, extra TEXT, UNIQUE(name))")
        await self.sql("CREATE INDEX ix_seeds_extra ON seeds(extra)")
        await self.sql("CREATE TABLE history (seed_id INTEGER REFERENCES seeds(id) ON DELETE CASCADE)")
        await self.sql("INSERT INTO seeds VALUES (2,'Erdnuss',0,'old'), (3,'Tomate',1,'new')")
        await self.sql("INSERT INTO history VALUES (2),(3)")
        await self.sql("CREATE TRIGGER seed_history AFTER INSERT ON seeds "
                       "BEGIN INSERT INTO history VALUES (NEW.id); END")
        await self.conn.commit()

    async def test_preserves_history_and_allows_reuse(self):
        await self.legacy()
        for _ in range(2):
            await self.conn.run_sync(migrate_seed_names)
        self.assertEqual((await self.sql("PRAGMA foreign_keys")).scalar(), 1)
        self.assertEqual((await self.sql("PRAGMA foreign_key_check")).all(), [])
        self.assertEqual((await self.sql("SELECT * FROM seeds ORDER BY id")).all(),
                         [(2, "Erdnuss", 0, "old"), (3, "Tomate", 1, "new")])
        self.assertIn("ix_seeds_extra", (await self.sql("PRAGMA index_list(seeds)")).scalars(1).all())
        await self.sql("INSERT INTO seeds VALUES (4,'Erdnuss',1,'replacement')")
        self.assertEqual((await self.sql("SELECT seed_id FROM history ORDER BY seed_id")).scalars().all(), [2, 3, 4])
        with self.assertRaises(IntegrityError):
            await self.sql("UPDATE seeds SET is_active=1 WHERE id=2")

    async def test_failure_rolls_back_table_replacement(self):
        await self.legacy()
        with patch.object(active_seed_name, "create", side_effect=RuntimeError("index failure")):
            with self.assertRaisesRegex(RuntimeError, "index failure"):
                await self.conn.run_sync(migrate_seed_names)
        self.assertEqual((await self.sql("PRAGMA foreign_keys")).scalar(), 1)
        self.assertEqual((await self.sql("SELECT count(*) FROM history")).scalar(), 2)
        with self.assertRaises(IntegrityError):
            await self.sql("UPDATE seeds SET name='Erdnuss' WHERE id=3")
        await self.conn.rollback()
        await self.conn.run_sync(migrate_seed_names)

    async def test_standalone_index(self):
        await self.sql("CREATE TABLE seeds (id INTEGER PRIMARY KEY, name TEXT, is_active BOOLEAN)")
        await self.sql("CREATE UNIQUE INDEX unique_names ON seeds(name)")
        await self.conn.commit()
        await self.conn.run_sync(migrate_seed_names)
        await self.sql("INSERT INTO seeds VALUES (1,'Tomate',0), (2,'Tomate',1)")
        with self.assertRaises(IntegrityError):
            await self.sql("INSERT INTO seeds VALUES (3,'Tomate',1)")

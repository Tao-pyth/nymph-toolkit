"""B14-03 calendar boundaries, durability and existing Core connection routes."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import closing
from datetime import timedelta
from pathlib import Path
import sqlite3
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nymph_toolkit.contracts import (
    HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec,
    OperationFailure, Placement, TemporaryUnavailable,
)
from nymph_toolkit.contracts.calendar import (
    CALENDAR_READ_CONTRACT, CALENDAR_READ_KEY, CALENDAR_WRITE_CONTRACT, CALENDAR_WRITE_KEY,
)
from nymph_toolkit.core import FileStore, HybridGroup, Runtime
from nymph_toolkit.subsystems.calendar import factory
from nymph_toolkit.subsystems.calendar._store import APPLICATION_ID, FORMAT_VERSION, Store

MIDNIGHT = "2026-12-03T00:00:00Z"
ONE = "2026-12-03T01:00:00Z"
TWO = "2026-12-03T02:00:00Z"


def group_at(root, placement):
    store = FileStore(root / "core", root / "archive", retention=timedelta(days=1),
                      batch_size=16, flush_interval=.05)
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), store)
    group.register_module(
        ModuleSpec("calendar", ModuleKind.SUBSYSTEM),
        ModuleAdvertisement("calendar", "1.14.0", (CALENDAR_READ_CONTRACT, CALENDAR_WRITE_CONTRACT)),
        "nymph_toolkit.subsystems.calendar:factory", {"path": str(root / "calendar.db")}, placement,
    )
    for name in ("user", "nymph"):
        group.register_module(
            ModuleSpec(name, ModuleKind.SUBSYSTEM, ("calendar",)),
            ModuleAdvertisement(name, "example-1", ()),
            "examples.interaction_setup:requester_factory", {}, Placement.LOCAL,
        )
    return group


class CalendarStoreTests(unittest.TestCase):
    def test_existing_database_with_missing_constraints_is_rejected_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory).resolve() / "calendar.db"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.execute(
                    "CREATE TABLE schedules (sequence INTEGER, schedule_id TEXT, start_utc TEXT, end_utc TEXT)",
                )
                connection.executemany(
                    "INSERT INTO schedules VALUES (?, ?, ?, ?)",
                    [
                        (1, "duplicate", "2026-12-03T00:00:00.000000Z", "2026-12-03T01:00:00.000000Z"),
                        (2, "duplicate", "2026-12-03T01:00:00.000000Z", "2026-12-03T02:00:00.000000Z"),
                    ],
                )
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={FORMAT_VERSION}")

            with self.assertRaises(sqlite3.DatabaseError):
                Store(str(path)).initialize()

            with closing(sqlite3.connect(path)) as connection, connection:
                rows = connection.execute(
                    "SELECT sequence, schedule_id, start_utc, end_utc FROM schedules ORDER BY sequence",
                ).fetchall()
            self.assertEqual(rows, [
                (1, "duplicate", "2026-12-03T00:00:00.000000Z", "2026-12-03T01:00:00.000000Z"),
                (2, "duplicate", "2026-12-03T01:00:00.000000Z", "2026-12-03T02:00:00.000000Z"),
            ])


class CalendarIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_write_routes_timezones_overlap_and_restart(self):
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                original = None
                for restored in (False, True):
                    group = group_at(root, placement)
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        user = group.client("user")
                        await user.bind(CALENDAR_WRITE_KEY, "calendar", timeout=5)
                        nymph = group.client("nymph")
                        await nymph.bind(CALENDAR_READ_KEY, "calendar", timeout=5)
                        query = await nymph.prepare(CALENDAR_READ_KEY, timeout=5)
                        try:
                            if restored:
                                page = await query.acall("query", MIDNIGHT, ONE, timeout=5)
                                self.assertEqual(page["schedules"][:1], [original])
                            else:
                                original = await user.invoke(
                                    CALENDAR_WRITE_KEY, "register", "one",
                                    start="2026-12-03T09:00:00+09:00",
                                    end="2026-12-03T10:00:00+09:00", timeout=5,
                                )
                                self.assertIsInstance(original, dict, repr(original))
                                self.assertEqual(original["start"], "2026-12-03T00:00:00.000000Z")
                                self.assertEqual(original["end"], "2026-12-03T01:00:00.000000Z")
                                again = await user.invoke(
                                    CALENDAR_WRITE_KEY, "register", "one", start=MIDNIGHT, end=ONE, timeout=5,
                                )
                                self.assertEqual(again, original)
                                conflict = await user.invoke(
                                    CALENDAR_WRITE_KEY, "register", "one", start=MIDNIGHT, end=TWO, timeout=5,
                                )
                                self.assertEqual(conflict.code, "calendar.conflict")
                                for schedule_id, start, end in (
                                    ("before", "2026-12-02T23:00:00Z", MIDNIGHT),
                                    ("after", ONE, TWO),
                                    ("overlaps", "2026-12-02T23:45:00Z", "2026-12-03T00:15:00Z"),
                                ):
                                    result = await user.invoke(
                                        CALENDAR_WRITE_KEY, "register", schedule_id, start=start, end=end, timeout=5,
                                    )
                                    self.assertIsInstance(result, dict, repr(result))
                                page = await query.acall("query", MIDNIGHT, ONE, limit=1, timeout=5)
                                self.assertEqual(page["schedules"], [original])
                                self.assertTrue(page["has_more"])
                                second = await query.acall(
                                    "query", MIDNIGHT, ONE, after=page["after"], limit=1, timeout=5,
                                )
                                self.assertEqual([s["schedule_id"] for s in second["schedules"]], ["overlaps"])
                                self.assertFalse(second["has_more"])
                                empty = await query.acall("query", TWO, "2026-12-03T02:30:00.5Z", timeout=5)
                                self.assertEqual(empty, {"schedules": [], "after": 0, "has_more": False})
                                for start, end in (
                                    (MIDNIGHT, MIDNIGHT),
                                    (ONE, MIDNIGHT),
                                    ("2026-12-03T00:00:00", ONE),
                                    ("0001-01-01T00:00:00+01:00", ONE),
                                ):
                                    invalid = await user.invoke(
                                        CALENDAR_WRITE_KEY, "register", "invalid",
                                        start=start, end=end, timeout=5,
                                    )
                                    self.assertIsInstance(invalid, OperationFailure)
                                    self.assertEqual(invalid.code, "calendar.invalid")
                                exact = await query.acall("query", MIDNIGHT, ONE, after=True, timeout=5)
                                self.assertEqual(exact.code, "calendar.invalid")
                        finally:
                            await query.close()
                    finally:
                        await runtime.stop()
                    self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))

    async def test_unreadable_storage_is_not_an_empty_window(self):
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                group = group_at(root, placement)
                runtime = Runtime(group)
                await runtime.start()
                try:
                    nymph = group.client("nymph")
                    await nymph.bind(CALENDAR_READ_KEY, "calendar", timeout=5)
                    original = root / "calendar.db"
                    original.replace(root / "calendar.saved")
                    outcome = await nymph.invoke(CALENDAR_READ_KEY, "query", MIDNIGHT, ONE, timeout=5)
                    self.assertIsInstance(outcome, OperationFailure)
                    self.assertEqual(outcome.code, "calendar.storage")
                    self.assertFalse(original.exists())
                    self.assertTrue((root / "calendar.saved").exists())
                finally:
                    await runtime.stop()

class CalendarLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_start_preserves_an_existing_database_with_application_tables(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        path = root / "existing.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE SQLiteNotes (note TEXT)")
            db.execute("INSERT INTO SQLiteNotes VALUES (?)", ("keep",))
        context = SimpleNamespace(settings=SimpleNamespace(max_frame_bytes=65536), provide=lambda *args: None)
        calendar = factory(context, {"path": str(path)})
        try:
            with self.assertRaisesRegex(ValueError, "identity or version"):
                await calendar.start()
        finally:
            await calendar.stop()
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("PRAGMA application_id").fetchone(), (0,))
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (0,))
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("SQLiteNotes",)])
            self.assertEqual(db.execute("SELECT note FROM SQLiteNotes").fetchall(), [("keep",)])

    async def test_cancelling_request_preserves_in_flight_write_until_stop_drains(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = SimpleNamespace(max_frame_bytes=65536)
            class Control:
                async def publish_usage(self, *args, **kwargs):
                    pass
            context = SimpleNamespace(settings=settings, core=Control(), provide=lambda *args: None)
            model = factory(context, {"path": str(Path(directory).resolve() / "calendar.db")})
            await model.start()
            entered, release = threading.Event(), threading.Event()
            register = model.store.register

            def delayed(*args):
                entered.set()
                if not release.wait(5):
                    raise TimeoutError("Calendar test did not release the writer")
                return register(*args)

            with patch.object(model.store, "register", side_effect=delayed):
                try:
                    registration = asyncio.create_task(model.register("save", start=MIDNIGHT, end=ONE))
                    self.assertTrue(await asyncio.to_thread(entered.wait, 3))
                    self.assertIsInstance(await model.query(MIDNIGHT, ONE), TemporaryUnavailable)
                    registration.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await registration
                    stopping = asyncio.create_task(model.stop())
                    await asyncio.sleep(0)
                    self.assertFalse(stopping.done())
                finally:
                    release.set()
                    await model.stop()
            await stopping
            saved = model.store.query("2026-12-03T00:00:00.000000Z", "2026-12-03T01:00:00.000000Z", 0, 2)
            self.assertEqual([row["schedule_id"] for row in saved["schedules"]], ["save"])

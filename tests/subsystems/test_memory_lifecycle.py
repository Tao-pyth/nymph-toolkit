"""B18-02 atomic Memory revisions and explicit active-reference evidence."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nymph_toolkit.contracts import Placement
from nymph_toolkit.contracts.memory import MEMORY_KEY, MEMORY_LIFECYCLE_KEY, MEMORY_SEARCH_KEY
from nymph_toolkit.core import Runtime
from nymph_toolkit.subsystems.memory._store import APPLICATION_ID, SCHEMA, Store
from tests.subsystems.test_memory import record
from tests.subsystems.test_memory_integration import group_at


class MemoryLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_oversized_references_can_be_split_on_the_same_connection(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            config = {"path": str(root / "memory.db"), "enable_lifecycle": True}
            ids = [f"r{i:0127d}" for i in range(256)]
            store = Store(**config)
            await store.start()
            try:
                for i, key in enumerate(ids):
                    await store.execute("put", record(key))
                    receipt = await store.execute("forget", f"c{i:0127d}", key)
                    self.assertEqual(receipt["status"], "forgotten")
            finally:
                await store.stop()
            for provider in Placement:
                with self.subTest(provider=provider):
                    group = group_at(root, Placement.LOCAL, provider, config, lifecycle=True)
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("nymph")
                        await client.bind(MEMORY_LIFECYCLE_KEY, "memory", timeout=5)
                        link = await client.prepare(MEMORY_LIFECYCLE_KEY, timeout=5)
                        try:
                            result = await link.acall("references", ids, timeout=5)
                            self.assertEqual(result.code, "memory.references_capacity")
                            for batch in (ids[:128], ids[128:]):
                                result = await link.acall("references", batch, timeout=5)
                                rows = result["references"]
                                self.assertEqual([row["record_id"] for row in rows], batch)
                                self.assertTrue(all(row["state"] == "forgotten" for row in rows))
                            short = [str(i) for i in range(256)]
                            result = await link.acall("references", short, timeout=5)
                            self.assertEqual([row["record_id"] for row in result["references"]], short)
                        finally:
                            await link.close()
                    finally:
                        await runtime.stop()

    async def _legacy(self, filename):
        original = Store(str(filename))
        await original.start()
        try:
            await original.execute("put", record("old", content="港の観測は誤記。"))
            await original.execute("put", record("kept", content="別の観測。"))
        finally:
            await original.stop()

    async def test_migrates_existing_db_and_filters_inactive_rows_across_restart(self):
        for provider in Placement:
            with self.subTest(provider=provider), TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                database = root / "memory.db"
                await self._legacy(database)
                with closing(sqlite3.connect(database)) as connection:
                    self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (1,))

                settings = {"path": str(database), "enable_lifecycle": True, "enable_search": True}
                group = group_at(root, Placement.LOCAL, provider, settings, search=True, lifecycle=True)
                runtime = Runtime(group)
                await runtime.start()
                try:
                    client = group.client("nymph")
                    for key in (MEMORY_KEY, MEMORY_SEARCH_KEY, MEMORY_LIFECYCLE_KEY):
                        await client.bind(key, "memory", timeout=5)
                    async def change(operation, *args):
                        return await client.invoke(MEMORY_LIFECYCLE_KEY, operation, *args, timeout=5)

                    new = record("new", content="港の観測を訂正。", source="dummy:amended")
                    receipt = await change("supersede", "amend-1", "old", new)
                    self.assertEqual((receipt["status"], receipt["replacement_id"]), ("superseded", "new"))
                    self.assertEqual(await change("get_change", "amend-1"), receipt)
                    direct = await client.prepare(MEMORY_LIFECYCLE_KEY, timeout=5)
                    try:
                        self.assertEqual(await direct.acall("get_change", "amend-1", timeout=5), receipt)
                    finally:
                        await direct.close()
                    equivalent = dict(new, occurred_at="2026-11-23T00:30:00Z")
                    self.assertEqual(await change("supersede", "amend-1", "old", equivalent), receipt)
                    self.assertEqual((await change("forget", "amend-1", "kept")).code, "memory.command_conflict")
                    self.assertEqual((await change("forget", "amend-2", "old")).code, "memory.inactive")
                    self.assertEqual((await change("supersede", "duplicate-target", "kept", new)).code, "memory.conflict")
                    self.assertEqual((await change("get_change", "duplicate-target")).code, "memory.not_found")
                    self.assertEqual((await client.invoke(MEMORY_KEY, "get", "old", timeout=5)).code, "memory.inactive")
                    old = record("old", content="港の観測は誤記。")
                    self.assertEqual((await client.invoke(MEMORY_KEY, "put", old, timeout=5)).code, "memory.inactive")
                    result = await client.invoke(MEMORY_SEARCH_KEY, "search", [["港"]], timeout=5)
                    self.assertEqual([(hit["record_id"], hit["source"]) for hit in result["matches"]],
                                     [("new", "dummy:amended")])
                    retired = await change("forget", "forget-1", "new")
                    self.assertEqual((retired["status"], retired["replacement_id"]), ("forgotten", None))
                    self.assertEqual(await change("forget", "forget-1", "new"), retired)
                    refs = (await change("references", ["unknown", "old", "new", "kept"]))["references"]
                    self.assertEqual([(row["state"], row["replacement_id"], row["command_id"]) for row in refs], [
                        ("missing", None, None), ("superseded", "new", "amend-1"),
                        ("forgotten", None, "forget-1"), ("active", None, None),
                    ])
                    self.assertEqual((await change("references", ["old", "old"])).code, "memory.invalid")
                finally:
                    await runtime.stop()

                for enabled in (False, True):
                    config = dict(settings, enable_lifecycle=enabled)
                    group = group_at(root, Placement.LOCAL, provider, config, search=True, lifecycle=enabled)
                    restarted = Runtime(group)
                    await restarted.start()
                    try:
                        client = group.client("nymph")
                        await client.bind(MEMORY_KEY, "memory", timeout=5)
                        await client.bind(MEMORY_SEARCH_KEY, "memory", timeout=5)
                        self.assertEqual(bool(await client.candidates(MEMORY_LIFECYCLE_KEY)), enabled)
                        query = await client.invoke(MEMORY_KEY, "query", timeout=5)
                        self.assertEqual([row["record_id"] for row in query["records"]], ["kept"])
                        self.assertEqual(await client.invoke(MEMORY_SEARCH_KEY, "search", [["港"]], timeout=5), {"matches": []})
                        self.assertEqual((await client.invoke(MEMORY_KEY, "get", "new", timeout=5)).code, "memory.inactive")
                        if enabled:
                            await client.bind(MEMORY_LIFECYCLE_KEY, "memory", timeout=5)
                            self.assertEqual(await client.invoke(MEMORY_LIFECYCLE_KEY, "get_change", "amend-1", timeout=5),
                                             receipt)
                            self.assertEqual(await client.invoke(MEMORY_LIFECYCLE_KEY, "get_change", "forget-1", timeout=5),
                                             retired)
                    finally:
                        await restarted.stop()
                with closing(sqlite3.connect(database)) as connection:
                    self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (2,))
                    self.assertEqual(connection.execute("SELECT count(*) FROM records").fetchone(), (3,))
                    self.assertEqual(connection.execute("SELECT count(*) FROM record_changes").fetchone(), (2,))

    async def test_supersede_rolls_back_both_rows_and_history_limits_preserve_receipts(self):
        with TemporaryDirectory() as directory:
            database = Path(directory).resolve() / "memory.db"
            await self._legacy(database)
            store = Store(str(database), enable_lifecycle=True)
            await store.start()
            try:
                with closing(sqlite3.connect(database, isolation_level=None)) as connection:
                    connection.execute("""CREATE TRIGGER injected_failure BEFORE INSERT ON record_changes
                        BEGIN SELECT RAISE(ABORT, 'injected'); END""")
                    replacement = record("new")
                    failed = await store.execute("supersede", "amend-1", "old", replacement)
                    self.assertEqual(failed.code, "memory.storage")
                    self.assertEqual((await store.execute("get", "old"))["record_id"], "old")
                    self.assertEqual((await store.execute("get", "new")).code, "memory.not_found")
                    self.assertEqual((await store.execute("get_change", "amend-1")).code, "memory.not_found")
                    connection.execute("DROP TRIGGER injected_failure")
                    with patch("nymph_toolkit.subsystems.memory._lifecycle._COMMAND_LIMIT", 1):
                        completed = await store.execute("supersede", "amend-1", "old", replacement)
                        self.assertEqual(completed["status"], "superseded")
                        self.assertEqual((await store.execute("forget", "forget-1", "kept")).code, "memory.history_full")
                        self.assertEqual(await store.execute("supersede", "amend-1", "old", replacement), completed)
                        self.assertEqual((await store.execute("get", "kept"))["record_id"], "kept")
            finally:
                await store.stop()

    async def test_rejects_lifecycle_schema_missing_constraints_without_mutation(self):
        with TemporaryDirectory() as directory:
            database = Path(directory).resolve() / "memory.db"
            await self._legacy(database)
            with closing(sqlite3.connect(database)) as connection:
                connection.execute("""CREATE TABLE record_changes (
                    command_id TEXT, record_id TEXT, status TEXT,
                    replacement_id TEXT, request_sha256 TEXT, changed_at TEXT
                )""")
                connection.execute("PRAGMA user_version = 2")
                connection.commit()
            original = database.read_bytes()

            store = Store(str(database), enable_lifecycle=True)
            with self.assertRaisesRegex(ValueError, "Invalid Memory lifecycle schema"):
                await store.start()
            self.assertEqual(database.read_bytes(), original)

    async def test_named_unique_index_preserves_originals_during_migration(self):
        with TemporaryDirectory() as directory:
            database = Path(directory).resolve() / "memory.db"
            with closing(sqlite3.connect(database)) as connection:
                connection.execute(SCHEMA.replace(" UNIQUE", "", 1))
                connection.execute("CREATE UNIQUE INDEX legacy_ids ON records(record_id)")
                connection.execute("PRAGMA user_version = 1")
                connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            await self._legacy(database)

            store = Store(str(database), enable_lifecycle=True)
            await store.start()
            try:
                self.assertEqual((await store.execute("get", "old"))["content"], "港の観測は誤記。")
                self.assertEqual((await store.execute("get", "kept"))["sequence"], 2)
            finally:
                await store.stop()
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (2,))

    async def test_invalid_original_keys_leave_format_one_unchanged(self):
        cases = (
            (" UNIQUE", None),
            (" NOT NULL", None),
            (" PRIMARY KEY AUTOINCREMENT", None),
            (" UNIQUE", "CREATE UNIQUE INDEX partial_ids ON records(record_id) WHERE kind = 'k'"),
            (" UNIQUE", "CREATE UNIQUE INDEX compound_ids ON records(record_id, kind)"),
        )
        for removed, index in cases:
            with self.subTest(removed=removed, index=index), TemporaryDirectory() as directory:
                database = Path(directory).resolve() / "memory.db"
                with closing(sqlite3.connect(database)) as connection:
                    connection.execute(SCHEMA.replace(removed, "", 1))
                    if index is not None:
                        connection.execute(index)
                    connection.execute("PRAGMA user_version = 1")
                    connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                    connection.execute("INSERT INTO records VALUES(1, 'old', 'k', 's', '{}', '2026-12-01')")
                    connection.commit()
                original = database.read_bytes()
                with self.assertRaisesRegex(ValueError, "Invalid Memory record constraints|requires unique record IDs"):
                    await Store(str(database), enable_lifecycle=True).start()
                self.assertEqual(database.read_bytes(), original)

    async def test_migration_validation_failure_preserves_legacy_database(self):
        with TemporaryDirectory() as directory:
            database = Path(directory).resolve() / "memory.db"
            await self._legacy(database)
            original = database.read_bytes()
            with patch("nymph_toolkit.subsystems.memory._lifecycle.validate",
                       side_effect=ValueError("injected migration check failure")):
                with self.assertRaisesRegex(ValueError, "injected migration check failure"):
                    await Store(str(database), enable_lifecycle=True).start()
            self.assertEqual(database.read_bytes(), original)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (1,))
                self.assertEqual(connection.execute("SELECT record_id FROM records ORDER BY sequence").fetchall(),
                                 [("old",), ("kept",)])

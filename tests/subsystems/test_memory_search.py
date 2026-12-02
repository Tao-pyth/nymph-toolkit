"""Evaluate the frozen Memory search cases through published contracts."""

# SPDX-License-Identifier: Apache-2.0
import json
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nymph_toolkit.contracts import OperationFailure, Placement
from nymph_toolkit.contracts.memory import MEMORY_KEY, MEMORY_SEARCH_KEY
from nymph_toolkit.core import Runtime
from nymph_toolkit.subsystems.memory._search import normalize_concepts
from nymph_toolkit.subsystems.memory._store import Store
from tests.subsystems.test_memory import record
from tests.subsystems.test_memory_integration import group_at


class MemorySearchTests(unittest.IsolatedAsyncioTestCase):
    async def test_fixed_cases_and_sources_on_existing_db_through_both_placements(self):
        fixture = Path(__file__).parents[1] / "fixtures/memory_search_cases.json"
        corpus = json.loads(fixture.read_text(encoding="utf-8"))
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            group = group_at(root, Placement.LOCAL, Placement.LOCAL)
            runtime = Runtime(group)
            await runtime.start()
            expected = {}
            try:
                client = group.client("nymph")
                self.assertFalse(await client.candidates(MEMORY_SEARCH_KEY))
                await client.bind(MEMORY_KEY, "memory", timeout=5)
                for key, kind, source_kind, content in corpus["records"]:
                    receipt = await client.invoke(MEMORY_KEY, "put", record(
                        key, kind=kind, source_kind=source_kind, content=content, source=f"dummy:search:{key}",
                    ), timeout=5)
                    self.assertEqual(receipt["record_id"], key)
                    expected[key] = receipt
            finally:
                await runtime.stop()
            for placement in Placement:
                group = group_at(root, Placement.LOCAL, placement, {
                    "path": str(root / "memory.db"), "enable_search": True,
                }, search=True)
                runtime = Runtime(group)
                await runtime.start()
                try:
                    client = group.client("nymph")
                    await client.bind(MEMORY_KEY, "memory", timeout=5)
                    await client.bind(MEMORY_SEARCH_KEY, "memory", timeout=5)
                    link = await client.prepare(MEMORY_SEARCH_KEY, timeout=5)
                    try:
                        for case in corpus["cases"]:
                            with self.subTest(placement=placement, case=case):
                                options = {key: case[key] for key in ("kind", "source_kind", "limit") if key in case}
                                via_core = await client.invoke(
                                    MEMORY_SEARCH_KEY, "search", case["concepts"], timeout=5, **options,
                                )
                                direct = await link.acall("search", case["concepts"], timeout=5, **options)
                                self.assertEqual(direct, via_core)
                                self.assertEqual([item["record_id"] for item in direct["matches"]], case["expected"])
                                for hit in direct["matches"]:
                                    original = expected[hit["record_id"]]
                                    self.assertEqual(self._projection(hit), self._projection(original))
                                    self.assertNotIn("content", hit)
                                    self.assertEqual(len(hit["matched_terms"]), len(case["concepts"]))
                                    self.assertEqual(hit["primary_matches"], sum(
                                        phrase == group[0] for phrase, group in zip(
                                            hit["matched_terms"], normalize_concepts(case["concepts"]), strict=True,
                                        )
                                    ))
                        bad_groups = ([], ["雨"], [[" ", "雨"]], [["Ａ", "a"]], [["a" * 65]], [["nul\x00"]])
                        for invalid in bad_groups:
                            failed = await link.acall("search", invalid, timeout=5)
                            self.assertIsInstance(failed, OperationFailure)
                            self.assertEqual(failed.code, "memory.invalid")
                    finally:
                        await link.close()
                    self.assertEqual(await client.invoke(MEMORY_KEY, "get", "rain-observed", timeout=5),
                                     expected["rain-observed"])
                finally:
                    await runtime.stop()
                self.assertTrue(group.process("memory").cleanup_confirmed)
            with closing(sqlite3.connect(root / "memory.db")) as connection:
                self.assertEqual(connection.execute("PRAGMA user_version").fetchone(), (1,))
                self.assertEqual(connection.execute("SELECT count(*) FROM records").fetchone(), (len(expected),))

    @staticmethod
    def _projection(record):
        return tuple(record[name] for name in ("record_id", "sequence", "source", "source_kind"))

    async def test_limit_is_explicit_and_filter_applies_before_scan_capacity(self):
        with TemporaryDirectory() as directory:
            store = Store(str(Path(directory).resolve() / "memory.db"))
            await store.start()
            try:
                await store.execute("put", record("needle", source_kind="observed"))
                await store.execute("put", record("another", source_kind="reported"))
                phrases = normalize_concepts([["雨"]])
                with patch("nymph_toolkit.subsystems.memory._store._SEARCH_ROW_LIMIT", 1):
                    overloaded = await store.execute("search", phrases, None, None, 1)
                    self.assertEqual(overloaded.code, "memory.search_capacity")
                    scoped = await store.execute("search", phrases, None, "observed", 1)
                    self.assertEqual([item["record_id"] for item in scoped["matches"]], ["needle"])
                invalid = await store.execute("search", phrases, None, None, True)
                self.assertEqual(invalid.code, "memory.invalid")
            finally:
                await store.stop()

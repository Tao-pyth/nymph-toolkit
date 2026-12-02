"""Teacher decisions preserve source, revision and stored results across restarts."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest

from nymph_toolkit.contracts import Placement
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_KEY
from nymph_toolkit.contracts.japanese_review import COGNITION_REVIEW_KEY, TEACHER_REVIEW_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.core import Runtime
from nymph_toolkit.subsystems.cognition import factory
from nymph_toolkit.subsystems.cognition._japanese import JapaneseStore
from nymph_toolkit.subsystems.cognition._review import MAX_CANDIDATES, ReviewStore
from tests.subsystems.test_japanese_segmentation import group_at, original

ORIGINAL = {"record_id": "ambiguous", "text": "猫が紙をきる", "source": "synthetic:b16:correction"}
OLD = [["猫", "猫"], ["が", "が"], ["紙", "紙"], ["を", "を"], ["きる", "着る"]]
CORRECTED = [*OLD[:-1], ["きる", "切る"]]
NEW = {"record_id": "unknown", "text": "犬が魚を食べた", "source": "synthetic:b16:new"}
NEW_ANNOTATION = [["犬", "犬"], ["が", "が"], ["魚", "魚"], ["を", "を"], ["食べた", "食べる"]]
REJECTED = {"record_id": "rejected", "text": "子が葉を拾った", "source": "synthetic:b16:rejected"}
REJECTED_ANNOTATION = [["子", "子"], ["が", "が"], ["葉", "葉"], ["を", "を"], ["拾った", "拾う"]]


class JapaneseReviewTests(unittest.IsolatedAsyncioTestCase):
    async def run_reviews(self, client):
        async def review(operation, *args, **kwargs):
            return await client.invoke(TEACHER_REVIEW_KEY, operation, *args, timeout=10, **kwargs)

        proposed = await review(
            "propose", "correction", ORIGINAL["record_id"],
            reason="teacher_correction", annotation=CORRECTED, expected_revision=0,
        )
        self.assertEqual(proposed["status"], "pending")
        self.assertEqual((proposed["source"], proposed["text"]), (ORIGINAL["source"], ORIGINAL["text"]))
        self.assertEqual(proposed["annotation"], CORRECTED)
        self.assertEqual((await review(
            "propose", "correction", ORIGINAL["record_id"],
            reason="teacher_correction", annotation=OLD, expected_revision=0,
        )).code, "review.conflict")
        self.assertEqual((await review(
            "propose", "invalid", ORIGINAL["record_id"],
            reason="teacher_correction", annotation=CORRECTED, expected_revision=True,
        )).code, "review.invalid")
        stale = await review(
            "propose", "stale", ORIGINAL["record_id"],
            reason="ambiguous", annotation=OLD, expected_revision=0,
        )
        self.assertEqual(stale["status"], "pending")
        current = await client.invoke(
            COGNITION_JAPANESE_KEY, "get_annotation", ORIGINAL["record_id"], timeout=10,
        )
        self.assertEqual(current["annotation"], OLD)
        self.assertEqual(current["fingerprint"], proposed["fingerprint"])

        approved = await review("decide", "correction", decision="approve")
        self.assertEqual((approved["status"], approved["learning"]["revision"]), ("approved", 1))
        self.assertEqual(await review("get_candidate", "correction"), approved)
        self.assertEqual(await review("decide", "correction", decision="approve"), approved)
        self.assertEqual((await review("decide", "correction", decision="reject")).code, "review.conflict")
        self.assertEqual((await review("decide", "stale", decision="approve")).code, "cognition.revision_conflict")
        self.assertEqual(await review("get_candidate", "stale"), stale)
        current = await client.invoke(
            COGNITION_JAPANESE_KEY, "get_annotation", ORIGINAL["record_id"], timeout=10,
        )
        self.assertEqual((current["annotation"], current["revision"]), (CORRECTED, 1))

        for candidate, row, annotation, decision in (
            ("new", NEW, NEW_ANNOTATION, "approve"),
            ("reject", REJECTED, REJECTED_ANNOTATION, "reject"),
        ):
            proposed = await review(
                "propose", candidate, row["record_id"],
                reason="unknown_word", annotation=annotation, expected_revision=None,
            )
            self.assertEqual(proposed["status"], "pending")
            self.assertIsNone(proposed["learning"])
            prior = await client.invoke(COGNITION_JAPANESE_KEY, "get_annotation", row["record_id"], timeout=10)
            self.assertEqual(prior.code, "cognition.not_found")
            decided = await review("decide", candidate, decision=decision)
            self.assertEqual(await review("decide", candidate, decision=decision), decided)
            self.assertEqual(await review(
                "propose", candidate, row["record_id"],
                reason="unknown_word", annotation=annotation, expected_revision=None,
            ), decided)
        learned = await client.invoke(COGNITION_JAPANESE_KEY, "get_annotation", NEW["record_id"], timeout=10)
        self.assertEqual((learned["annotation"], learned["revision"]), (NEW_ANNOTATION, 0))
        absent = await client.invoke(COGNITION_JAPANESE_KEY, "get_annotation", REJECTED["record_id"], timeout=10)
        self.assertEqual(absent.code, "cognition.not_found")
        return {key: await review("get_candidate", key) for key in ("correction", "stale", "new", "reject")}

    async def test_decisions_and_evidence_survive_restart_in_both_placements(self):
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                expected = None
                for restored in (False, True):
                    group = group_at(root, placement, enable_review=True)
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("requester")
                        for key, provider in (
                            (MEMORY_KEY, "memory"), (COGNITION_JAPANESE_KEY, "cognition"),
                            (TEACHER_REVIEW_KEY, "review"),
                        ):
                            await client.bind(key, provider, timeout=5)
                        if not restored:
                            saved = {}
                            for row in (ORIGINAL, NEW, REJECTED):
                                value = await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
                                self.assertIsInstance(value, dict, repr(value))
                                saved[row["record_id"]] = value
                            value = await client.invoke(
                                COGNITION_JAPANESE_KEY, "teach", ORIGINAL["record_id"], annotation=OLD, timeout=5,
                            )
                            self.assertIsInstance(value, dict, repr(value))
                            expected = await self.run_reviews(client)
                        else:
                            for key, value in expected.items():
                                self.assertEqual(await client.invoke(
                                    TEACHER_REVIEW_KEY, "get_candidate", key, timeout=10,
                                ), value)
                        for key, value in saved.items():
                            self.assertEqual(await client.invoke(MEMORY_KEY, "get", key, timeout=5), value)
                    finally:
                        await runtime.stop()
                    self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))


def _sample(record_id, base_form="猫"):
    return {"record_id": record_id, "fingerprint": "a" * 64, "source_kind": "imagined",
            "tokens": ["猫"], "concepts": [], "base_forms": [base_form]}


class JapaneseReviewStorageTests(unittest.TestCase):
    def _store(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        store = ReviewStore(str(Path(directory).resolve() / "japanese.db"), "memory")
        store.open()
        self.addCleanup(store.close)
        return store

    def _propose(self, store, candidate, record, expected=None):
        return store.execute("propose", _sample(record), candidate, "unknown_word", expected, "synthetic:b16", "猫")

    def test_optional_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            config = {"path": str(root / "model.db"), "memory_module_id": "memory"}
            keys = []
            context = SimpleNamespace(settings=SimpleNamespace(max_frame_bytes=65536),
                                      provide=lambda key, _: keys.append(key))
            factory(context, config)
            self.assertNotIn(COGNITION_REVIEW_KEY, keys)
            with self.assertRaisesRegex(ValueError, "requires japanese_path"):
                factory(context, dict(config, enable_japanese_review=True))

            store_path = str(root / "japanese.db")
            with closing(JapaneseStore(store_path, "memory")) as old_store:
                old_store.open()
                old_store.execute("learn", _sample("old-record"))
                old_annotation = old_store.execute("get_annotation", "old-record")
            with closing(ReviewStore(store_path, "memory")) as upgraded_store:
                upgraded_store.open()
                self.assertEqual(upgraded_store.execute("get_annotation", "old-record"), old_annotation)
                saved = self._propose(upgraded_store, "pending", "new-record")
            with closing(JapaneseStore(store_path, "memory")) as disabled_store:
                disabled_store.open()
                self.assertEqual(disabled_store.execute("get_annotation", "old-record"), old_annotation)
            with closing(ReviewStore(store_path, "memory")) as reenabled_store:
                reenabled_store.open()
                self.assertEqual(reenabled_store.execute("get_candidate", "pending"), saved)

    def test_failed_candidate_write_rolls_back_sample_and_history(self):
        store = self._store()
        store.execute("learn", _sample("existing", "ねこ"))
        before = self._propose(store, "correction", "existing", expected=0)
        store.connection.execute(
            "CREATE TRIGGER bad_result BEFORE UPDATE ON teacher_reviews_v1 "
            "BEGIN SELECT RAISE(ABORT, 'injected decision write failure'); END"
        )
        self.assertEqual(store.execute("decide", "correction", "approve").code, "cognition.storage")
        self.assertEqual(store.execute("get_candidate", "correction"), before)
        self.assertEqual(store.execute("get_annotation", "existing")["annotation"], [["猫", "ねこ"]])
        self.assertEqual(store.connection.execute("SELECT count(*) FROM corrections").fetchone()[0], 0)
        store.connection.execute("DROP TRIGGER bad_result")
        self.assertEqual(store.execute("decide", "correction", "approve")["learning"]["revision"], 1)
        self.assertEqual(store.connection.execute("SELECT count(*) FROM corrections").fetchone()[0], 1)
        store.connection.execute("UPDATE teacher_reviews_v1 SET learning='{}'")
        store.close()
        with self.assertRaisesRegex(sqlite3.DatabaseError, "Invalid Japanese review"):
            store.open()
        with closing(sqlite3.connect(store.path)) as connection:
            self.assertEqual(connection.execute("SELECT learning FROM teacher_reviews_v1").fetchone(), ("{}",))

    def test_full_capacity_preserves_existing_learning_and_decisions(self):
        store = self._store()
        for index in range(255):
            self.assertIsInstance(store.execute("learn", _sample(f"record-{index}")), dict)
        self._propose(store, "last", "last-record")
        self.assertEqual(store.execute("decide", "last", "approve")["learning"]["sequence"], 256)
        self._propose(store, "overflow", "extra")
        self.assertEqual(store.execute("decide", "overflow", "approve").code, "cognition.full")
        self.assertEqual(store.execute("get_candidate", "overflow")["status"], "pending")
        before = store.execute(
            "propose", _sample("record-0", "ねこ"), "correct", "teacher_correction", 0, "synthetic:b16", "猫",
        )
        self.assertEqual(before["status"], "pending")
        self.assertEqual(store.execute("decide", "correct", "approve")["learning"]["revision"], 1)
        for index in range(MAX_CANDIDATES - 3):
            value = self._propose(store, f"case-{index}", "extra")
            self.assertEqual(value["status"], "pending")
        self.assertEqual(self._propose(store, "new-case", "extra").code, "review.full")
        self.assertEqual(self._propose(store, "last", "last-record")["status"], "approved")
        self.assertEqual(store.execute("decide", "overflow", "reject")["status"], "rejected")
        self.assertEqual(store.connection.execute("SELECT count(*) FROM samples").fetchone()[0], 256)

"""Teacher decisions preserve source, revision and stored results across restarts."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import closing
import asyncio
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nymph_toolkit.contracts import OutcomeUnknown, Placement
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_KEY
from nymph_toolkit.contracts.japanese_review import COGNITION_REVIEW_KEY, TEACHER_REVIEW_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY, MEMORY_LIFECYCLE_KEY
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
    async def test_approval_refuses_a_different_memory_with_the_same_record_id(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory).resolve()
            other = first / "other"
            other.mkdir()
            for root in (first, other):
                if root == other:
                    # Restore only the stopped review DB. The new Memory has a
                    # different source under the same ID and identical text.
                    (other / "japanese.db").write_bytes((first / "japanese.db").read_bytes())
                group = group_at(root, Placement.LOCAL, enable_review=True)
                runtime = Runtime(group)
                await runtime.start()
                try:
                    client = group.client("requester")
                    await client.bind(MEMORY_KEY, "memory", timeout=5)
                    await client.bind(TEACHER_REVIEW_KEY, "review", timeout=5)
                    value = original(NEW)
                    if root == other:
                        value["source"] = "synthetic:other"
                    await client.invoke(MEMORY_KEY, "put", value, timeout=5)
                    if root == first:
                        pending = await client.invoke(
                            TEACHER_REVIEW_KEY, "propose", "new", NEW["record_id"], reason="unknown_word",
                            annotation=NEW_ANNOTATION, expected_revision=None, timeout=10,
                        )
                        self.assertEqual(pending["status"], "pending")
                    else:
                        result = await client.invoke(TEACHER_REVIEW_KEY, "decide", "new", decision="approve", timeout=10)
                        self.assertEqual(result.code, "review.conflict")
                        self.assertEqual(await client.invoke(TEACHER_REVIEW_KEY, "get_candidate", "new", timeout=5),
                                         pending)
                finally:
                    await runtime.stop()

    async def test_approval_rechecks_pending_sources_but_preserves_final_decisions(self):
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                group = group_at(root, placement, enable_review=True, enable_lifecycle=True)
                runtime = Runtime(group)
                await runtime.start()
                try:
                    client = group.client("requester")
                    for key, provider in (
                        (MEMORY_KEY, "memory"), (MEMORY_LIFECYCLE_KEY, "memory"),
                        (COGNITION_JAPANESE_KEY, "cognition"), (TEACHER_REVIEW_KEY, "review"),
                    ):
                        await client.bind(key, provider, timeout=5)

                    async def review(operation, *args, **kwargs):
                        return await client.invoke(TEACHER_REVIEW_KEY, operation, *args, timeout=10, **kwargs)

                    async def annotation(row):
                        return await client.invoke(
                            COGNITION_JAPANESE_KEY, "get_annotation", row["record_id"], timeout=5,
                        )

                    for row in (ORIGINAL, NEW):
                        await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
                    await review("propose", "first", ORIGINAL["record_id"], reason="unknown_word",
                                 annotation=OLD, expected_revision=None)
                    approved = await review("decide", "first", decision="approve")
                    self.assertEqual(approved["status"], "approved")
                    previous = await annotation(ORIGINAL)
                    correction = await review("propose", "fix", ORIGINAL["record_id"], reason="teacher_correction",
                                              annotation=CORRECTED, expected_revision=0)
                    lesson = await review("propose", "new", NEW["record_id"], reason="unknown_word",
                                          annotation=NEW_ANNOTATION, expected_revision=None)
                    await client.invoke(MEMORY_LIFECYCLE_KEY, "forget", "remove", NEW["record_id"], timeout=5)
                    await client.invoke(MEMORY_LIFECYCLE_KEY, "supersede", "replace", ORIGINAL["record_id"],
                                        original(REJECTED), timeout=5)
                    for pending in (lesson, correction):
                        candidate = pending["candidate_id"]
                        result = await review("decide", candidate, decision="approve")
                        self.assertEqual(result.code, "memory.inactive")
                        self.assertEqual(await review("get_candidate", candidate), pending)
                        rejected = await review("decide", candidate, decision="reject")
                        self.assertEqual(rejected["status"], "rejected")
                        conflict = await review("decide", candidate, decision="approve")
                        self.assertEqual(conflict.code, "review.conflict")
                    self.assertEqual(await review("decide", "first", decision="approve"), approved)
                    self.assertEqual(await annotation(ORIGINAL), previous)
                    for row in (NEW, REJECTED):
                        self.assertEqual((await annotation(row)).code, "cognition.not_found")
                finally:
                    await runtime.stop()
                with closing(sqlite3.connect(root / "japanese.db")) as connection:
                    self.assertEqual(connection.execute("SELECT count(*) FROM corrections").fetchone(), (0,))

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


    async def test_uncertain_approval_is_read_back_without_a_second_vote(self):
        for outcome in ("cancelled", "lost"):
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as directory:
                group = group_at(Path(directory).resolve(), Placement.LOCAL, enable_review=True)
                runtime = Runtime(group)
                try:
                    await runtime.start()
                    client = group.client("requester")
                    for key, provider in ((MEMORY_KEY, "memory"), (TEACHER_REVIEW_KEY, "review"),
                                          (COGNITION_JAPANESE_KEY, "cognition")):
                        await client.bind(key, provider, timeout=5)
                    await client.invoke(MEMORY_KEY, "put", original(ORIGINAL), timeout=5)
                    await client.invoke(COGNITION_JAPANESE_KEY, "teach", ORIGINAL["record_id"], annotation=OLD, timeout=5)
                    review = await client.prepare(TEACHER_REVIEW_KEY, timeout=5)
                    try:
                        proposed = await review.acall("propose", "fix", ORIGINAL["record_id"], reason="teacher_correction",
                                                      annotation=CORRECTED, expected_revision=0, timeout=10)
                        self.assertEqual(proposed["status"], "pending")
                        acall = type(review).acall
                        committed, release_reply = asyncio.Event(), asyncio.Event()
                        votes = []

                        async def withhold_reply(link, operation, *args, **kwargs):
                            result = await acall(link, operation, *args, **kwargs)
                            if link is not review and operation == "decide":
                                votes.append(result)
                                committed.set()
                                await release_reply.wait()
                                if outcome == "lost":
                                    raise OutcomeUnknown("missing-reply")
                            return result

                        with patch.object(type(review), "acall", withhold_reply):
                            vote = asyncio.create_task(review.acall("decide", "fix", decision="approve", timeout=10))
                            try:
                                await asyncio.wait_for(committed.wait(), 5)
                                if outcome == "cancelled":
                                    vote.cancel()
                            finally:
                                release_reply.set()
                            with self.assertRaises(asyncio.CancelledError if outcome == "cancelled" else OutcomeUnknown):
                                await vote
                            confirmed = await review.acall("get_candidate", "fix", timeout=5)
                            self.assertEqual(votes, [confirmed])
                        current = await client.invoke(COGNITION_JAPANESE_KEY, "get_annotation", ORIGINAL["record_id"], timeout=5)
                        self.assertEqual((confirmed["learning"]["revision"], current["revision"], current["annotation"]),
                                         (1, 1, CORRECTED))
                    finally:
                        await review.close()
                finally:
                    await runtime.stop()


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
        store.close()
        store.open()
        self.assertEqual(store.execute("get_candidate", "last")["learning"]["sequence"], 256)
        self.assertEqual(store.execute("get_candidate", "overflow")["status"], "rejected")
        self.assertEqual(store.execute("get_candidate", "case-0")["status"], "pending")
        restored = store.execute("get_annotation", "record-0")
        self.assertEqual((restored["revision"], restored["fingerprint"]), (1, before["fingerprint"]))
        self.assertEqual(self._propose(store, "after-restart", "extra").code, "review.full")

    def test_approval_receipts_must_match_the_original_lesson_and_command(self):
        for damage in ("sequence", "missing_command", "wrong_decision"):
            with self.subTest(damage=damage):
                store = self._store()
                self._propose(store, "new", "record")
                new = store.execute("decide", "new", "approve")
                store.execute("propose", _sample("record", "ねこ"), "fix", "teacher_correction", 0, "synthetic:b16", "猫")
                correction = store.execute("decide", "fix", "approve")
                # A genuine later change is valid; compare with immutable
                # history rather than requiring today's lesson to equal its first version.
                store.close()
                store.open()
                self.assertEqual(store.execute("get_candidate", "new"), new)
                self.assertEqual(store.execute("get_candidate", "fix"), correction)
                if damage == "sequence":
                    candidate, receipt = "new", dict(new["learning"], sequence=2)
                elif damage == "missing_command":
                    self._propose(store, "other", "record", expected=0)
                    candidate = "other"
                    command = "ntk-review:" + hashlib.sha256(b"other").hexdigest()
                    receipt = dict(correction["learning"], command_id=command)
                else:
                    candidate, receipt = "fix", dict(correction["learning"], status="no_change", revision=0)
                encoded = json.dumps(receipt)
                store.connection.execute("UPDATE teacher_reviews_v1 SET status='approved',learning=? WHERE candidate_id=?",
                                         (encoded, candidate))
                store.close()
                with self.assertRaisesRegex(sqlite3.DatabaseError, "Invalid Japanese review"):
                    store.open()
                with closing(sqlite3.connect(store.path)) as db:
                    saved = db.execute("SELECT learning FROM teacher_reviews_v1 WHERE candidate_id=?", (candidate,)).fetchone()
                    self.assertEqual(saved, (encoded,))

    def test_command_collision_and_full_history_leave_the_proposal_pending(self):
        store = self._store()
        original = _sample("record")
        store.execute("learn", original)
        reserved_id = "ntk-review:" + hashlib.sha256(b"collision").hexdigest()
        existing = store.execute("correct", original, reserved_id, 0)
        self.assertEqual(existing["status"], "no_change")
        for candidate, expected in (("collision", "review.conflict"), ("overflow", "cognition.history_full")):
            before = self._propose(store, candidate, "record", expected=0)
            # The store suite tests the exact 4096 boundary. One occupied slot
            # exercises the review transaction's handling of the same refusal.
            with patch("nymph_toolkit.subsystems.cognition._store.MAX_CORRECTIONS", 1):
                self.assertEqual(store.execute("decide", candidate, "approve").code, expected)
            self.assertEqual(store.execute("get_candidate", candidate), before)
        self.assertEqual(store.execute("get_annotation", "record")["revision"], 0)
        self.assertEqual(store.connection.execute("SELECT count(*) FROM corrections").fetchone()[0], 1)

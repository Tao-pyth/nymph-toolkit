"""B14-02 aligns the teacher's original sentence with selected Memory observations."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from nymph_toolkit.contracts import OperationFailure, OutcomeUnknown, Placement
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_KEY
from nymph_toolkit.contracts.event_observation import EVENT_OBSERVATION_KEY, TEACHER_EVENT_ALIGNMENT_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.core import Runtime
from tests.subsystems.test_japanese_segmentation import group_at, original
from tests.subsystems.test_japanese_structure import load_cases

TEXT = {"record_id": "example-text", "text": "魚を犬が食べる", "source": "synthetic:b14:teacher"}
UNKNOWN = {"record_id": "insufficient", "text": "山羊が魚を食べる", "source": "synthetic:b14:teacher"}
EVENT = {"actor": "犬", "target": "魚", "action": "食べる", "negated": False}
SOURCE = "synthetic:b14:event:matching"
OCCURRED_AT = "2026-12-03T09:10:00+09:00"


class EventAlignmentTests(unittest.IsolatedAsyncioTestCase):
    async def test_selects_exact_observation_and_preserves_provenance_after_restart(self):
        corpus = load_cases()
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                prior = None
                for restored in (False, True):
                    group = group_at(root, placement, predicates=corpus["predicates"], enable_observation_alignment=True)
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("requester")
                        for key, provider in (
                            (MEMORY_KEY, "memory"),
                            (COGNITION_JAPANESE_KEY, "cognition"),
                            (EVENT_OBSERVATION_KEY, "observations"),
                            (TEACHER_EVENT_ALIGNMENT_KEY, "alignment"),
                        ):
                            await client.bind(key, provider, timeout=5)
                        if not restored:
                            for row in corpus["training"]:
                                value = await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
                                self.assertIsInstance(value, dict, repr(value))
                                value = await client.invoke(
                                    COGNITION_JAPANESE_KEY, "teach", row["record_id"],
                                    annotation=row["annotation"], timeout=5,
                                )
                                self.assertIsInstance(value, dict, repr(value))
                            stored_text = await client.invoke(MEMORY_KEY, "put", original(TEXT), timeout=5)
                            self.assertIsInstance(stored_text, dict, repr(stored_text))
                            value = await client.invoke(MEMORY_KEY, "put", original(UNKNOWN), timeout=5)
                            self.assertIsInstance(value, dict, repr(value))
                            match = await client.invoke(
                                EVENT_OBSERVATION_KEY, "record", "matching",
                                event=EVENT, source=SOURCE, occurred_at=OCCURRED_AT, timeout=5,
                            )
                            self.assertIsInstance(match, dict, repr(match))
                            retry = await client.invoke(
                                EVENT_OBSERVATION_KEY, "record", "matching", event=EVENT, source=SOURCE,
                                occurred_at="2026-12-03T00:10:00Z", timeout=5,
                            )
                            self.assertEqual(retry, match)
                            other = await client.invoke(
                                EVENT_OBSERVATION_KEY, "record", "differing",
                                event=dict(EVENT, actor="鳥", negated=True),
                                source="synthetic:b14:event:differing", occurred_at=OCCURRED_AT, timeout=5,
                            )
                            self.assertIsInstance(other, dict, repr(other))

                        alignment = await client.prepare(TEACHER_EVENT_ALIGNMENT_KEY, timeout=5)
                        try:
                            exact = await alignment.acall("compare", TEXT["record_id"], "matching", timeout=10)
                            self.assertEqual(exact["status"], "matches", exact)
                            self.assertEqual(exact["differences"], [])
                            self.assertEqual(exact["text_record"]["source"], TEXT["source"])
                            observation = exact["observation"]
                            self.assertEqual(observation, match)
                            self.assertEqual(observation["source"], SOURCE)
                            self.assertEqual(observation["occurred_at"], "2026-12-03T00:10:00+00:00")
                            self.assertEqual(len(observation["fingerprint"]), 64)
                            differs = await alignment.acall("compare", TEXT["record_id"], "differing", timeout=10)
                            self.assertEqual(differs["status"], "differs")
                            self.assertEqual(differs["differences"], [
                                {"field": "actor", "text": "犬", "observation": "鳥"},
                                {"field": "negated", "text": False, "observation": True},
                            ])
                            missing = await alignment.acall("compare", TEXT["record_id"], "missing-event", timeout=10)
                            self.assertEqual(missing["status"], "missing_observation")
                            self.assertEqual(missing["observation_id"], "missing-event")
                            unknown = await alignment.acall("compare", UNKNOWN["record_id"], "matching", timeout=10)
                            self.assertEqual(unknown["status"], "insufficient_evidence")
                            self.assertEqual(unknown["observation"]["record_id"], "matching")
                            invalid = await alignment.acall("compare", TEXT["record_id"], TEXT["record_id"], timeout=10)
                            self.assertEqual(invalid.code, "event.not_observation")
                            no_text = await alignment.acall("compare", "missing-text", "matching", timeout=10)
                            self.assertEqual(no_text.code, "memory.not_found")
                        finally:
                            await alignment.close()

                        current = (exact, differs, missing, unknown)
                        if restored:
                            self.assertEqual(current, prior)
                        prior = current
                        saved = await client.invoke(MEMORY_KEY, "get", TEXT["record_id"], timeout=5)
                        self.assertEqual(saved, stored_text)
                    finally:
                        await runtime.stop()
                    self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))

    async def test_lost_observation_reply_is_reconciled_by_reading(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        group = group_at(root, Placement.LOCAL, predicates=load_cases()["predicates"], enable_observation_alignment=True)
        runtime = Runtime(group)
        self.addAsyncCleanup(runtime.stop)
        await runtime.start()
        client = group.client("requester")
        await client.bind(EVENT_OBSERVATION_KEY, "observations", timeout=5)
        observations = await client.prepare(EVENT_OBSERVATION_KEY, timeout=5)
        self.addAsyncCleanup(observations.close)
        acall = type(observations).acall
        writes = []

        async def lose_reply(link, operation, *args, **kwargs):
            value = await acall(link, operation, *args, **kwargs)
            if operation == "put":
                # Drop only the acknowledgement, after the real Memory commit.
                writes.append(value)
                raise OutcomeUnknown("test-observation-reply")
            return value

        with patch.object(type(observations), "acall", lose_reply):
            with self.assertRaises(OutcomeUnknown):
                await observations.acall("record", "lost", event=EVENT, source=SOURCE, occurred_at=OCCURRED_AT, timeout=5)
            current = await observations.acall("get_observation", "lost", timeout=5)
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0]["record_id"], "lost")
        self.assertEqual((current["record_id"], current["source"], current["occurred_at"], current["event"]),
                         ("lost", SOURCE, "2026-12-03T00:10:00+00:00", EVENT))
        self.assertEqual(len(current["fingerprint"]), 64)

    async def test_failed_observation_lookup_is_not_reported_as_missing(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        group = group_at(root, Placement.LOCAL, predicates=load_cases()["predicates"], enable_observation_alignment=True)
        runtime = Runtime(group)
        self.addAsyncCleanup(runtime.stop)
        await runtime.start()
        client = group.client("requester")
        await client.bind(MEMORY_KEY, "memory", timeout=5)
        saved = await client.invoke(MEMORY_KEY, "put", original(TEXT), timeout=5)
        self.assertIsInstance(saved, dict)
        await client.bind(TEACHER_EVENT_ALIGNMENT_KEY, "alignment", timeout=5)
        alignment = await client.prepare(TEACHER_EVENT_ALIGNMENT_KEY, timeout=5)
        self.addAsyncCleanup(alignment.close)
        acall = type(alignment).acall

        async def fail_lookup(link, operation, *args, **kwargs):
            if operation == "get_observation":
                raise OutcomeUnknown("test-observation-lookup")
            return await acall(link, operation, *args, **kwargs)

        with patch.object(type(alignment), "acall", fail_lookup):
            with self.assertRaises(OutcomeUnknown):
                await alignment.acall("compare", TEXT["record_id"], "event", timeout=5)

    async def test_invalid_registration_and_read_error_are_distinct(self):
        corpus = load_cases()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            group = group_at(root, Placement.LOCAL, predicates=corpus["predicates"], enable_observation_alignment=True)
            runtime = Runtime(group)
            await runtime.start()
            try:
                client = group.client("requester")
                await client.bind(EVENT_OBSERVATION_KEY, "observations", timeout=5)
                invalid = await client.invoke(
                    EVENT_OBSERVATION_KEY, "record", "invalid",
                    event=dict(EVENT, negated=1), source=SOURCE, occurred_at=OCCURRED_AT, timeout=5,
                )
                self.assertIsInstance(invalid, OperationFailure)
                self.assertEqual(invalid.code, "event.invalid")
                missing = await client.invoke(
                    EVENT_OBSERVATION_KEY, "get_observation", "missing", timeout=5,
                )
                self.assertIsInstance(missing, OperationFailure)
                self.assertEqual(missing.code, "memory.not_found")
                with closing(sqlite3.connect(root / "memory.db", timeout=1)) as locking:
                    locking.execute("BEGIN EXCLUSIVE")
                    blocked = await client.invoke(
                        EVENT_OBSERVATION_KEY, "get_observation", "missing", timeout=5,
                    )
                    self.assertIsInstance(blocked, OperationFailure)
                    self.assertEqual(blocked.code, "memory.storage")
            finally:
                await runtime.stop()

"""Versioned B16 evaluation of approved, held-out, known and rejected material."""

# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest

from nymph_toolkit.contracts import Placement
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_KEY
from nymph_toolkit.contracts.cognition_structure import COGNITION_STRUCTURE_KEY
from nymph_toolkit.contracts.japanese_review import TEACHER_REVIEW_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.core import Runtime
from tests.subsystems.test_japanese_curriculum import score_evaluation
from tests.subsystems.test_japanese_segmentation import group_at, original
from tests.subsystems.test_japanese_structure import load_cases

CORPUS = Path(__file__).resolve().parents[1] / "fixtures" / "japanese_review" / "v1.json"


class JapaneseReviewEvaluationTests(unittest.IsolatedAsyncioTestCase):
    async def _observe(self, client, cases):
        results = {}
        for case in cases:
            result = await client.invoke(COGNITION_JAPANESE_KEY, "segment", case["text"], limit=1, timeout=10)
            self.assertIsInstance(result, dict, repr(result))
            tokens = result["candidates"][0]["tokens"]
            self.assertEqual("".join(token["surface"] for token in tokens), case["text"])
            metrics = score_evaluation(
                [case], {case["record_id"]: [[token["surface"], token["base_form"]] for token in tokens]},
            )
            structure = await client.invoke(COGNITION_STRUCTURE_KEY, "interpret", case["text"], timeout=10)
            self.assertIsInstance(structure, dict, repr(structure))
            action = structure["action"]["base_form"] if structure["status"] == "interpreted" else None
            results[case["group"]] = (metrics, structure["status"], action)
        return results

    def _assert_marks(self, result, *, matched, expected, predicted, status, action, unknown=0):
        self.assertEqual(result, ({
            "boundary": dict(matched=4, expected=4, predicted=4),
            "base_form": dict(matched=matched, expected=expected, predicted=predicted),
            "unknown": dict(matched=unknown, expected=unknown, predicted=unknown),
        }, status, action))

    async def _learn_and_evaluate(self, client, corpus):
        for row in (*corpus["training"], corpus["rejected"]):
            saved = await client.invoke(MEMORY_KEY, "put", original(row), timeout=10)
            self.assertIsInstance(saved, dict, repr(saved))
        for row in corpus["training"]:
            learned = await client.invoke(
                COGNITION_JAPANESE_KEY, "teach", row["record_id"], annotation=row["annotation"], timeout=10,
            )
            self.assertIsInstance(learned, dict, repr(learned))

        cases = corpus["evaluation"]
        by_group = {case["group"]: case for case in cases}
        before = await self._observe(client, cases)
        for name in ("corrected", "held_out"):
            self._assert_marks(before[name], matched=4, expected=5, predicted=5, status="interpreted", action="着る")
        self._assert_marks(before["established"], matched=5, expected=5, predicted=5,
                           status="interpreted", action="拾う")
        self._assert_marks(before["rejected"], matched=4, expected=4, predicted=4,
                           status="insufficient_evidence", action=None, unknown=1)
        corrected = await client.invoke(
            TEACHER_REVIEW_KEY, "propose", "fix", by_group["corrected"]["record_id"], reason="teacher_correction",
            annotation=by_group["corrected"]["acceptable"][0], expected_revision=0, timeout=10,
        )
        rejected = await client.invoke(
            TEACHER_REVIEW_KEY, "propose", "decline", corpus["rejected"]["record_id"], reason="unknown_word",
            annotation=corpus["rejected"]["annotation"], expected_revision=None, timeout=10,
        )
        self.assertEqual((corrected["status"], rejected["status"]), ("pending", "pending"))
        self.assertEqual(await self._observe(client, cases), before)
        decline = await client.invoke(TEACHER_REVIEW_KEY, "decide", "decline", decision="reject", timeout=10)
        self.assertEqual(decline["status"], "rejected")
        self.assertEqual(await self._observe(client, cases), before)
        fix = await client.invoke(TEACHER_REVIEW_KEY, "decide", "fix", decision="approve", timeout=10)
        self.assertEqual((fix["status"], fix["learning"]["revision"]), ("approved", 1))
        self.assertEqual(fix["fingerprint"], corrected["fingerprint"])

        after = await self._observe(client, cases)
        for name in ("corrected", "held_out"):
            self._assert_marks(after[name], matched=5, expected=5, predicted=5, status="interpreted", action="切る")
        for name in ("established", "rejected"):
            self.assertEqual(after[name], before[name])
        return after, {"fix": fix, "decline": decline}

    async def test_approved_correction_changes_target_and_held_out_without_regressing_other_groups(self):
        corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
        self.assertEqual(corpus["version"], 1)
        held_out = next(case["text"] for case in corpus["evaluation"] if case["group"] == "held_out")
        self.assertNotIn(held_out, {row["text"] for row in (*corpus["training"], corpus["rejected"])})
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                for restored in (False, True):
                    group = group_at(
                        root, placement, predicates=load_cases()["predicates"], enable_review=True,
                    )
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("requester")
                        for key, provider in (
                            (MEMORY_KEY, "memory"), (TEACHER_REVIEW_KEY, "review"),
                            (COGNITION_JAPANESE_KEY, "cognition"), (COGNITION_STRUCTURE_KEY, "cognition"),
                        ):
                            await client.bind(key, provider, timeout=5)
                        if not restored:
                            evaluation, receipts = await self._learn_and_evaluate(client, corpus)
                        else:
                            self.assertEqual(await self._observe(client, corpus["evaluation"]), evaluation)
                            for key, receipt in receipts.items():
                                self.assertEqual(await client.invoke(
                                    TEACHER_REVIEW_KEY, "get_candidate", key, timeout=10,
                                ), receipt)
                            current = await client.invoke(
                                COGNITION_JAPANESE_KEY, "get_annotation", receipts["fix"]["record_id"], timeout=10,
                            )
                            self.assertEqual(current["revision"], receipts["fix"]["learning"]["revision"])
                            self.assertEqual(current["fingerprint"], receipts["fix"]["fingerprint"])
                    finally:
                        await runtime.stop()
                    self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))

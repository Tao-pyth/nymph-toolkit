"""MC-01 fixed synthetic examples. No subsystem startup or storage access."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace
import json
from pathlib import Path
import unittest
from unittest.mock import call, patch

from nymph_toolkit.subsystems.cognition._asset_trial import LegacyRecord, SyntheticTrial
from nymph_toolkit.subsystems.cognition._assets import (
    AssetRef, ExperienceSpan, FeatureOccurrence, ObservationRecord, Provenance,
)
from nymph_toolkit.subsystems.cognition._model import dump


FIXTURE = Path(__file__).parents[1] / "fixtures" / "cognition_assets" / "v1.json"


def sample(row):
    data = json.loads(row["payload"])
    ref = AssetRef(data["record_id"], row["revision"])
    reviews = tuple(dump(review) for review in row.get("reviews", ()))
    source = Provenance(data["record_id"], data["fingerprint"], data["source_kind"], row["source"], reviews)
    return LegacyRecord(ref, (), row["payload"], source)


def sleep_cycle(row):
    receipt = json.loads(row["receipt"])
    evidence, = json.loads(row["evidence"])
    ref = AssetRef(receipt["cycle_id"], receipt["revision"])
    dep = AssetRef(evidence["record_id"], evidence["annotation_revision"])
    source = Provenance(dep.asset_id, evidence["fingerprint"], evidence["source_kind"], row["source"])
    return LegacyRecord(ref, (dep,), dump(row), source)


class SyntheticAssetTests(unittest.TestCase):
    def setUp(self):
        data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.lesson = sample(data["lesson"])
        self.past = sample(data["past_lesson"])
        self.time = data["lesson"]["occurred_at"]
        self.cycle = sleep_cycle(data["cycle"])
        self.jp = sample(data["jp1"])

    def test_internal_layers_and_exact_refs(self):
        source = self.lesson.provenance
        observation = ObservationRecord(self.lesson.ref, source, (), self.time)
        span = ExperienceSpan(AssetRef("span", 1), source, (observation.ref,), observation.ref, 0, 1, "token")
        feature = FeatureOccurrence(AssetRef("word", 1), source, (span.ref,), span.ref, "猫")
        self.assertEqual(feature.span, span.ref)
        self.assertEqual(span.observation, AssetRef("lesson", 2))
        # L3-L6 have no concrete content or learning behavior in this prototype.
        higher = tuple(AssetRef(f"L{level}", 1) for level in range(3, 7))
        trial = SyntheticTrial((replace(self.cycle, dependencies=higher),))
        self.assertEqual(trial.read_legacy(self.cycle.ref).dependencies, higher)
        self.assertEqual(trial.held, {self.cycle.ref: "missing revision"})
        with self.assertRaises(ValueError):
            replace(self.cycle, dependencies=("L6",))
        for revision in (True, -1, None):
            with self.assertRaises(ValueError):
                AssetRef("lesson", revision)
        with self.assertRaises(ValueError):
            replace(span, stop=0)
        with self.assertRaises(ValueError):
            replace(feature, span=AssetRef("span", 2))
        with self.assertRaises(ValueError):
            replace(source, source="")

    def test_t05_shared_past_revision_and_self_reference(self):
        a2, b, a1 = AssetRef("A", 2), AssetRef("B", 1), AssetRef("A", 1)
        rows = (replace(self.lesson, ref=a2, dependencies=(b, a1)),
                replace(self.lesson, ref=b, dependencies=(a1,)), replace(self.lesson, ref=a1))
        trial = SyntheticTrial(rows)
        self.assertEqual(trial.held, {})
        self.assertEqual([row.ref for row in trial.commit(a2)], [a1, b, a2])
        trial = SyntheticTrial((replace(rows[0], dependencies=(a2,)), rows[2]))
        self.assertEqual(trial.held, {a2: "cycle"})
        self.assertEqual(trial.commit(a1)[0].ref, a1)

    def test_t05_return_via_another_revision_holds_only_dependents(self):
        a2, a1 = AssetRef("A", 2), AssetRef("A", 1)
        b, d, e, x, i = (AssetRef(name, 1) for name in "BDEXI")
        graph = {a2: (b,), b: (a1, x), a1: (a2,), d: (b,), e: (d,), x: (), i: ()}
        trial = SyntheticTrial(tuple(replace(self.lesson, ref=k, dependencies=v) for k, v in graph.items()))
        self.assertEqual(trial.held, {
            a2: "cycle", b: "cycle", a1: "cycle", d: "blocked dependency", e: "blocked dependency",
        })
        for ref in (x, i):
            self.assertEqual([row.ref for row in trial.commit(ref)], [ref])

    def test_missing_revision_does_not_fall_back_to_available_version(self):
        trial = SyntheticTrial((self.cycle, self.past))
        self.assertEqual(trial.held, {self.cycle.ref: "missing revision"})
        self.assertEqual(trial.commit(self.past.ref)[0].payload, self.past.payload)
        both = SyntheticTrial((self.cycle, self.past, self.lesson))
        lesson, cycle = both.commit(self.cycle.ref)
        self.assertEqual(lesson.payload, self.lesson.payload)
        self.assertEqual(cycle.dependencies, (lesson.ref,))
        self.assertIsNone(both.lookup(self.past.ref))
        with self.assertRaises(ValueError):
            SyntheticTrial((self.lesson, self.lesson))

    def test_t08_atomic_group_retry_and_reconciliation(self):
        lesson, cycle, jp = self.lesson.ref, self.cycle.ref, self.jp.ref
        rows = (self.cycle, self.jp, self.lesson)
        for event in ("normal", "failure before commit", "lost response"):
            with self.subTest(event=event):
                trial = SyntheticTrial(rows)
                independent = trial.commit(jp)
                convert = trial._convert

                def stage(ref):
                    if ref == cycle and event == "failure before commit":
                        raise RuntimeError("stopped after staging lesson")
                    return convert(ref)

                with patch.object(trial, "_convert", side_effect=stage) as attempted:
                    if event == "failure before commit":
                        with self.assertRaises(RuntimeError):
                            trial.commit(cycle)
                        self.assertIsNone(trial.lookup(lesson))
                        self.assertIsNone(trial.lookup(cycle))
                        attempted.side_effect = convert
                        result = trial.commit(cycle)
                    elif event == "lost response":
                        with self.assertRaises(TimeoutError):
                            trial.commit(cycle)
                            raise TimeoutError("response lost after commit")
                        result = trial.lookup(cycle)
                    else:
                        result = trial.commit(cycle)
                    self.assertEqual([row.ref for row in result], [lesson, cycle])
                    self.assertIs(trial.commit(lesson), result)
                    self.assertIs(trial.lookup(cycle), result)
                    self.assertIs(trial.lookup(jp), independent)
                    attempts = 2 if event == "failure before commit" else 1
                    self.assertEqual(attempted.call_args_list, [call(lesson), call(cycle)] * attempts)
                self.assertEqual(tuple(trial.read_legacy(row.ref) for row in rows), rows)

    def test_t09_withheld_source_preserves_legacy_and_only_converts_independent_sample(self):
        missing = replace(self.lesson, provenance=None)
        trial = SyntheticTrial((missing, self.cycle, self.jp))
        self.assertEqual(trial.held, {missing.ref: "missing source", self.cycle.ref: "blocked dependency"})
        for ref, reason in trial.held.items():
            with self.assertRaisesRegex(ValueError, reason):
                trial.commit(ref)
            self.assertIsNone(trial.lookup(ref))
        self.assertEqual(trial.read_legacy(missing.ref).payload, self.lesson.payload)
        self.assertIsNone(trial.read_legacy(missing.ref).provenance)
        self.assertEqual(trial.read_legacy(self.cycle.ref), self.cycle)
        self.assertIsNone(trial.lookup(self.jp.ref))
        converted, = trial.commit(self.jp.ref)
        self.assertEqual(converted.ref, AssetRef("jp1", 1))
        self.assertEqual(converted.payload, self.jp.payload)
        self.assertEqual(converted.provenance, self.jp.provenance)
        reviews = [json.loads(row) for row in converted.provenance.reviews]
        self.assertEqual([row["status"] for row in reviews], ["approved", "approved"])
        self.assertEqual(json.loads(reviews[1]["learning"])["revision"], 1)

"""B13-01 fixed curriculum, held-out scoring, and v1.12 public-contract baseline."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path
import tempfile
import unicodedata
import unittest

from examples.interaction_setup import group_at
from nymph_toolkit.contracts import OperationFailure, Placement
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.contracts.text_interaction import TEXT_INTERACTION_KEY
from nymph_toolkit.core import Runtime

CURRICULUM = Path(__file__).resolve().parents[1] / "fixtures" / "japanese_learning" / "v1.json"
SECTION_FIELDS = {
    "train": {"tokens"},
    "correction": {"before", "after"},
    "evaluation": {"acceptable"},
}
METRICS = ("boundary", "base_form", "unknown")


def _comparison_text(text):
    return "".join(
        character for character in unicodedata.normalize("NFKC", text)
        if not character.isspace() and not unicodedata.category(character).startswith("P")
    )


def _valid_atom(value):
    return (
        isinstance(value, str) and 0 < len(value.encode("utf-8")) <= 64
        and "\x00" not in value and not any(character.isspace() for character in value)
    )


def _validate_annotation(annotation, text, *, allow_unknown):
    if not isinstance(annotation, list) or not 1 <= len(annotation) <= 32:
        raise ValueError("An annotation requires 1 to 32 token pairs")
    for pair in annotation:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Each token needs a surface and a base form")
        surface, base_form = pair
        if not _valid_atom(surface) or not (
            _valid_atom(base_form) or (allow_unknown and base_form is None)
        ):
            raise ValueError("Invalid surface or base form")
    if "".join(surface for surface, _ in annotation) != text:
        raise ValueError("Annotation must reconstruct the original text")


def validate_curriculum(curriculum):
    if not isinstance(curriculum, dict) or set(curriculum) != {"version", *SECTION_FIELDS}:
        raise ValueError("Expected a version and the three curriculum sections")
    if type(curriculum["version"]) is not int or curriculum["version"] != 1:
        raise ValueError("Unrecognized curriculum version")
    record_ids = set()
    texts = set()
    known_surfaces = set()
    for section, fields in SECTION_FIELDS.items():
        rows = curriculum[section]
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"Empty or invalid {section} section")
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"record_id", "source", "text", *fields}:
                raise ValueError(f"Invalid {section} case fields")
            record_id, source, text = row["record_id"], row["source"], row["text"]
            if (
                not isinstance(record_id, str)
                or not record_id.startswith(f"b13-v1-{section}-")
                or record_id != record_id.strip()
                or "\x00" in record_id
            ):
                raise ValueError("Record ID must identify its curriculum section")
            if record_id in record_ids or len(record_id.encode("utf-8")) > 128:
                raise ValueError("Duplicate or oversized record ID")
            if source != f"synthetic:ntk:{record_id}":
                raise ValueError("Invalid synthetic source reference")
            if not _valid_atom(text):
                raise ValueError("Curriculum text must be a short, unspaced sentence")
            comparable = _comparison_text(text)
            if not comparable or comparable in texts:
                raise ValueError("Empty or duplicate original text")
            record_ids.add(record_id)
            texts.add(comparable)
            if section == "evaluation":
                alternatives = row["acceptable"]
                if not isinstance(alternatives, list) or not alternatives:
                    raise ValueError("Evaluation case must have an acceptable reading")
                for reading in alternatives:
                    _validate_annotation(reading, text, allow_unknown=True)
                    if any((surface in known_surfaces) != (base_form is not None)
                           for surface, base_form in reading):
                        raise ValueError("Evaluation known/unknown label disagrees with the taught surfaces")
            else:
                for field in fields:
                    _validate_annotation(row[field], text, allow_unknown=False)
                active = row["tokens"] if section == "train" else row["after"]
                known_surfaces.update(surface for surface, _ in active)
    if len(curriculum["train"]) + len(curriculum["correction"]) > 256:
        raise ValueError("Curriculum exceeds the current Cognition sample limit")


def load_curriculum():
    curriculum = json.loads(CURRICULUM.read_text(encoding="utf-8"))
    validate_curriculum(curriculum)
    return curriculum


def _marks(annotation):
    marks = {metric: set() for metric in METRICS}
    start = 0
    for surface, base_form in annotation:
        end = start + len(surface)
        marks["boundary"].add(end)
        if base_form is None:
            marks["unknown"].add((start, end))
        else:
            marks["base_form"].add((start, end, base_form))
        start = end
    marks["boundary"].remove(start)
    return marks


def score_evaluation(cases, predictions):
    if set(predictions) != {case["record_id"] for case in cases}:
        raise ValueError("Predictions must cover exactly the evaluation record IDs")
    totals = {metric: dict(matched=0, predicted=0, expected=0) for metric in METRICS}
    for case in cases:
        annotation = predictions[case["record_id"]]
        _validate_annotation(annotation, case["text"], allow_unknown=True)
        prediction = _marks(annotation)
        expected = min(
            map(_marks, case["acceptable"]),
            key=lambda marks: tuple(len(prediction[metric] ^ marks[metric]) for metric in METRICS),
        )
        for metric in METRICS:
            totals[metric]["matched"] += len(prediction[metric] & expected[metric])
            totals[metric]["predicted"] += len(prediction[metric])
            totals[metric]["expected"] += len(expected[metric])
    return totals


class JapaneseCurriculumTests(unittest.TestCase):
    def test_untrained_reference_counts_and_accepted_alternatives(self):
        cases = load_curriculum()["evaluation"]
        reference = {row["record_id"]: [[row["text"], None]] for row in cases}
        self.assertEqual(score_evaluation(cases, reference), {
            "boundary": dict(matched=0, predicted=0, expected=22),
            "base_form": dict(matched=0, predicted=0, expected=28),
            "unknown": dict(matched=0, predicted=10, expected=4),
        })
        predictions = {row["record_id"]: row["acceptable"][-1] for row in cases}
        for values in score_evaluation(cases, predictions).values():
            self.assertEqual(values["matched"], values["expected"])
            self.assertEqual(values["matched"], values["predicted"])

    def test_rejects_overlap_including_punctuation_only_variant_and_bad_labels(self):
        curriculum = load_curriculum()
        curriculum["evaluation"][0]["text"] = curriculum["train"][0]["text"] + "。"
        with self.assertRaisesRegex(ValueError, "duplicate original text"):
            validate_curriculum(curriculum)
        curriculum = load_curriculum()
        curriculum["evaluation"][0]["acceptable"][0][0][1] = None
        with self.assertRaisesRegex(ValueError, "known/unknown"):
            validate_curriculum(curriculum)


class JapaneseCurriculumPublicContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_teaching_and_correction_preserve_evidence_and_hold_out_evaluation(self):
        curriculum = load_curriculum()
        with tempfile.TemporaryDirectory() as directory:
            group = group_at(Path(directory).resolve(), storage=Placement.LOCAL)
            runtime = Runtime(group)
            await runtime.start()
            try:
                client = group.client("requester")
                await client.bind(TEXT_INTERACTION_KEY, "text", timeout=5)
                await client.bind(MEMORY_KEY, "memory", timeout=5)

                async def text_call(operation, *args, **kwargs):
                    return await client.invoke(TEXT_INTERACTION_KEY, operation, *args, timeout=5, **kwargs)

                for section in ("train", "correction"):
                    for row in curriculum[section]:
                        with self.subTest(record_id=row["record_id"]):
                            record_id = row["record_id"]
                            saved = await text_call("observe", {
                                "record_id": record_id,
                                "kind": "knowledge",
                                "content": row["text"],
                                "source_kind": "imagined",
                                "source": row["source"],
                                "occurred_at": "2026-12-03T00:00:00Z",
                            })
                            self.assertIsInstance(saved, dict, repr(saved))
                            fingerprint = hashlib.sha256(json.dumps(
                                saved, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                            ).encode("ascii")).hexdigest()
                            before = row["tokens"] if section == "train" else row["before"]
                            tokens = [surface for surface, _ in before]
                            receipt = await text_call("learn", record_id, tokens=tokens, concepts=[])
                            self.assertIsInstance(receipt, dict, repr(receipt))
                            self.assertEqual(receipt["fingerprint"], fingerprint)
                            revision = await text_call("get_revision", record_id)
                            self.assertEqual((revision["revision"], revision["tokens"]), (0, tokens))
                            if section == "correction":
                                tokens = [surface for surface, _ in row["after"]]
                                result = await text_call(
                                    "correct", record_id, command_id=f"fix-{record_id}",
                                    expected_revision=0, tokens=tokens, concepts=[],
                                )
                                self.assertEqual((result["revision"], result["status"]), (1, "applied"))
                                revision = await text_call("get_revision", record_id)
                                self.assertEqual((revision["revision"], revision["tokens"]), (1, tokens))
                            self.assertEqual(revision["fingerprint"], fingerprint)
                            self.assertEqual(await client.invoke(MEMORY_KEY, "get", record_id, timeout=5), saved)
                for row in curriculum["evaluation"]:
                    record_id = row["record_id"]
                    original = await client.invoke(MEMORY_KEY, "get", record_id, timeout=5)
                    revision = await text_call("get_revision", record_id)
                    self.assertIsInstance(original, OperationFailure)
                    self.assertEqual(original.code, "memory.not_found")
                    self.assertIsInstance(revision, OperationFailure)
                    self.assertEqual(revision.code, "cognition.not_found")
            finally:
                await runtime.stop()
            self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))

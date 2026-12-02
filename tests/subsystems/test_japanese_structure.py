"""B14-01 roles, predicate features, held-out clauses, and old configurations."""

# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from nymph_toolkit.contracts import OperationFailure, Placement
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_KEY
from nymph_toolkit.contracts.cognition_structure import COGNITION_STRUCTURE_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.core import Runtime
from nymph_toolkit.subsystems.cognition import factory
from tests.subsystems.test_japanese_segmentation import group_at, original

CORPUS = Path(__file__).resolve().parents[1] / "fixtures" / "japanese_structure" / "v1.json"


def load_cases():
    return json.loads(CORPUS.read_text(encoding="utf-8"))


class JapaneseStructureIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_independent_clauses_roles_past_negation_and_restart(self):
        corpus = load_cases()
        self.assertEqual(corpus["version"], 1)
        taught_texts = {row["text"] for row in corpus["training"]}
        evaluated_texts = {row["text"] for row in corpus["evaluation"]}
        self.assertEqual(len(taught_texts), 10)
        self.assertEqual(len(evaluated_texts), 13)
        self.assertFalse(taught_texts & evaluated_texts)
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                first = None
                for restored in (False, True):
                    group = group_at(root, placement, predicates=corpus["predicates"])
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("requester")
                        for key, provider in (
                            (MEMORY_KEY, "memory"),
                            (COGNITION_JAPANESE_KEY, "cognition"),
                            (COGNITION_STRUCTURE_KEY, "cognition"),
                        ):
                            await client.bind(key, provider, timeout=5)
                        if not restored:
                            empty = await client.invoke(
                                COGNITION_STRUCTURE_KEY, "interpret", corpus["evaluation"][0]["text"], timeout=5,
                            )
                            self.assertEqual(empty["status"], "insufficient_evidence")
                            for row in corpus["training"]:
                                saved = await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
                                self.assertIsInstance(saved, dict, repr(saved))
                                result = await client.invoke(
                                    COGNITION_JAPANESE_KEY, "teach", row["record_id"],
                                    annotation=row["annotation"], timeout=5,
                                )
                                self.assertIsInstance(result, dict, repr(result))
                        prepared = await client.prepare(COGNITION_STRUCTURE_KEY, timeout=5)
                        try:
                            actual = []
                            for case in corpus["evaluation"]:
                                with self.subTest(text=case["text"]):
                                    text = case["text"]
                                    result = await prepared.acall("interpret", text, timeout=5)
                                    actual.append(result)
                                    self.assertEqual(result["status"], case["status"])
                                    self.assertEqual(result["text"], text)
                                    if case["status"] != "interpreted":
                                        self.assertEqual(set(result), {"text", "status"})
                                        continue
                                    for role in ("actor", "target"):
                                        part = result[role]
                                        self.assertEqual(part["text"], case[role])
                                        self.assertEqual(text[part["start"]:part["end"]], part["text"])
                                        self.assertEqual(text[part["end"]], part["particle"])
                                    self.assertEqual(result["action"]["base_form"], case["base_form"])
                                    verb = result["action"]
                                    self.assertEqual(text[verb["start"]:verb["end"]], verb["surface"])
                                    self.assertGreater(verb["support"], 0)
                                    self.assertEqual(result["tense"], case["tense"])
                                    self.assertIs(result["negated"], case["negated"])
                            complex_clause = await prepared.acall(
                                "interpret", "猫が食べた魚を食べる", timeout=5,
                            )
                            self.assertEqual(complex_clause["status"], "unsupported_structure")
                            invalid = await prepared.acall("interpret", "猫 は", timeout=5)
                            self.assertIsInstance(invalid, OperationFailure)
                            self.assertEqual(invalid.code, "cognition.invalid")
                        finally:
                            await prepared.close()
                        if restored:
                            self.assertEqual(actual, first)
                        first = actual
                    finally:
                        await runtime.stop()
                    self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))


class JapaneseStructureConfigTests(unittest.TestCase):
    def test_predicates_need_separate_japanese_storage_and_unique_valid_fields(self):
        context = SimpleNamespace(settings=SimpleNamespace(max_frame_bytes=65536), provide=lambda *args: None)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            regular = {"path": str(root / "legacy.db"), "memory_module_id": "memory"}
            predicate = load_cases()["predicates"][0]
            with self.assertRaisesRegex(ValueError, "requires japanese_path"):
                factory(context, dict(regular, japanese_predicates=[predicate]))
            config = dict(regular, japanese_path=str(root / "japanese.db"))
            for entries in ([predicate, predicate], [dict(predicate, negated=1)], []):
                with self.subTest(entries=entries), self.assertRaises(ValueError):
                    factory(context, dict(config, japanese_predicates=entries))

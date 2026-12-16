"""B13-01 Japanese annotations and segmentation through public Cognition contracts."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from nymph_toolkit.contracts import (
    HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec,
    OperationFailure, Placement,
)
from nymph_toolkit.contracts.cognition import COGNITION_CONTRACT, COGNITION_KEY
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_CONTRACT, COGNITION_JAPANESE_KEY
from nymph_toolkit.contracts.framing import result_frame_budget
from nymph_toolkit.contracts.cognition_structure import COGNITION_STRUCTURE_CONTRACT
from nymph_toolkit.contracts.event_observation import (
    COGNITION_OBSERVATION_ALIGNMENT_CONTRACT, EVENT_OBSERVATION_CONTRACT, TEACHER_EVENT_ALIGNMENT_CONTRACT,
)
from nymph_toolkit.contracts.japanese_review import COGNITION_REVIEW_CONTRACT, TEACHER_REVIEW_CONTRACT
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT, MEMORY_KEY, MEMORY_LIFECYCLE_CONTRACT
from nymph_toolkit.contracts.teacher_input import TEACHER_INPUT_CONTRACT, TEACHER_INPUT_KEY
from nymph_toolkit.contracts.text_dialogue import COGNITION_DIALOGUE_CONTRACT, TEXT_DIALOGUE_CONTRACT
from nymph_toolkit.core import FileStore, HybridGroup, Runtime
from nymph_toolkit.subsystems.cognition import factory
from nymph_toolkit.subsystems.cognition._japanese import segment
from tests.subsystems.test_japanese_curriculum import load_curriculum, score_evaluation


def limited_result_factory(context, config):
    # Give the model a smaller logical reply budget so ordinary Japanese words
    # exercise truncation. Core still sends the real RPC frames at the normal limit.
    settings = context.settings
    model_context = SimpleNamespace(settings=settings, core=context.core, provide=context.provide)
    config = dict(config)
    budget = config.pop("test_result_budget")
    model = factory(model_context, config)
    model_context.settings = replace(settings, max_frame_bytes=budget)
    return model


def group_at(root, placement, *, result_budget=None, predicates=None,
             enable_observation_alignment=False, enable_dialogue=False, enable_review=False,
             enable_lifecycle=False):
    store = FileStore(root / "core", root / "archive", retention=timedelta(days=1),
                      batch_size=16, flush_interval=.05)
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), store)
    memory_contracts = (MEMORY_CONTRACT,)
    memory_config = {"path": str(root / "memory.db")}
    if enable_lifecycle:
        memory_contracts += (MEMORY_LIFECYCLE_CONTRACT,)
        memory_config["enable_lifecycle"] = True
    group.register_module(
        ModuleSpec("memory", ModuleKind.SUBSYSTEM),
        ModuleAdvertisement("memory", "1.1.0", memory_contracts),
        "nymph_toolkit.subsystems.memory:factory",
        memory_config, placement,
    )
    cognition_config = {"path": str(root / "model.db"), "japanese_path": str(root / "japanese.db"),
                        "memory_module_id": "memory"}
    contracts = (COGNITION_CONTRACT, COGNITION_JAPANESE_CONTRACT)
    provider_factory = "nymph_toolkit.subsystems.cognition:factory"
    if predicates is not None:
        cognition_config["japanese_predicates"] = predicates
        contracts += (COGNITION_STRUCTURE_CONTRACT,)
    if result_budget is not None:
        cognition_config["test_result_budget"] = result_budget
        provider_factory = __name__ + ":limited_result_factory"
    if enable_observation_alignment:
        cognition_config["enable_observation_alignment"] = True
        contracts += (COGNITION_OBSERVATION_ALIGNMENT_CONTRACT,)
    if enable_dialogue:
        cognition_config["enable_japanese_dialogue"] = True
        contracts += (COGNITION_DIALOGUE_CONTRACT,)
    if enable_review:
        cognition_config["enable_japanese_review"] = True
        contracts += (COGNITION_REVIEW_CONTRACT,)
    cognition_version = "1.14.0" if predicates is not None else "1.13.0"
    if enable_dialogue:
        cognition_version = "1.15.0"
    if enable_review:
        cognition_version = "1.16.0"
    group.register_module(
        ModuleSpec("cognition", ModuleKind.SUBSYSTEM, ("memory",)),
        ModuleAdvertisement("cognition", cognition_version, contracts),
        provider_factory, cognition_config, placement,
    )
    dependencies = ("cognition",)
    if enable_dialogue:
        group.register_module(
            ModuleSpec("dialogue", ModuleKind.ADAPTER, ("cognition",)),
            ModuleAdvertisement("dialogue", "1.15.0", (TEXT_DIALOGUE_CONTRACT,)),
            "nymph_toolkit.adapters.text_dialogue:factory", {"cognition_module_id": "cognition"}, placement,
        )
        dependencies += ("dialogue",)
    if enable_review:
        group.register_module(
            ModuleSpec("review", ModuleKind.ADAPTER, ("cognition",)),
            ModuleAdvertisement("review", "1.16.0", (TEACHER_REVIEW_CONTRACT,)),
            "nymph_toolkit.adapters.teacher_input:review_factory",
            {"cognition_module_id": "cognition"}, placement,
        )
        dependencies += ("review",)
    if enable_observation_alignment:
        group.register_module(
            ModuleSpec("observations", ModuleKind.ADAPTER, ("memory",)),
            ModuleAdvertisement("observations", "1.14.0", (EVENT_OBSERVATION_CONTRACT,)),
            "nymph_toolkit.adapters.event_observation:factory", {"memory_module_id": "memory"}, placement,
        )
        group.register_module(
            ModuleSpec("alignment", ModuleKind.ADAPTER, ("observations", "cognition")),
            ModuleAdvertisement("alignment", "1.14.0", (TEACHER_EVENT_ALIGNMENT_CONTRACT,)),
            "nymph_toolkit.adapters.teacher_input:alignment_factory",
            {"memory_module_id": "memory", "observation_module_id": "observations",
             "cognition_module_id": "cognition"},
            placement,
        )
        dependencies += ("alignment",)
    group.register_module(
        ModuleSpec("requester", ModuleKind.SUBSYSTEM, dependencies),
        ModuleAdvertisement("requester", "test-1", ()), "examples.interaction_setup:requester_factory",
        {}, Placement.LOCAL,
    )
    return group


def original(row):
    return {
        "record_id": row["record_id"], "kind": "knowledge", "content": row["text"],
        "source_kind": "imagined", "source": row["source"], "occurred_at": "2026-12-03T00:00:00Z",
    }


class JapaneseResultBoundaryTests(unittest.TestCase):
    def test_frame_budget_returns_the_longest_complete_ranked_prefix(self):
        samples = [(index, {"tokens": ["はし"], "base_forms": [form]})
                   for index, form in enumerate(("橋", "箸", "端"), 1)]
        full = segment(samples, "はし", 3, 65536)
        self.assertEqual(len(full["candidates"]), 3)
        self.assertTrue(full["ambiguous"])
        self.assertNotIn("truncated", full)
        for count in (1, 2, 3):
            expected = dict(full, candidates=full["candidates"][:count])
            if count < 3:
                expected["truncated"] = True
            budget = result_frame_budget(expected)
            with self.subTest(count=count):
                self.assertEqual(segment(samples, "はし", 3, budget), expected)
                if count > 1:
                    below = segment(samples, "はし", 3, budget - 1)
                    self.assertEqual(below["candidates"], expected["candidates"][:-1])
                    self.assertTrue(below["truncated"])
                    self.assertTrue(below["ambiguous"])
        requested = segment(samples, "はし", 1, 65536)
        self.assertTrue(requested["ambiguous"])
        self.assertNotIn("truncated", requested)

    def test_db_and_sidecar_collisions_fail_before_sqlite_is_opened(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            context = SimpleNamespace(settings=SimpleNamespace(max_frame_bytes=65536))
            main = root / "model.db"
            for suffix in ("", "-journal", "-wal", "-shm"):
                auxiliary = root / (main.name + suffix)
                for first, second in ((main, auxiliary), (auxiliary, main)):
                    with self.subTest(primary=first.name, japanese=second.name):
                        config = {"path": str(first), "japanese_path": str(second), "memory_module_id": "memory"}
                        with self.assertRaisesRegex(ValueError, "separate database"):
                            factory(context, config)
            self.assertEqual(list(root.iterdir()), [])


class JapaneseSegmentationTests(unittest.IsolatedAsyncioTestCase):
    def assert_masks_match(self, values):
        for metric, counts in values.items():
            with self.subTest(metric=metric):
                self.assertEqual(counts["matched"], counts["expected"])
                self.assertEqual(counts["matched"], counts["predicted"])

    async def assess(self, link, cases):
        predictions = {}
        for case in cases:
            result = await link.acall("segment", case["text"], limit=1, timeout=5)
            self.assertIsInstance(result, dict, repr(result))
            self.assertEqual(result["text"], case["text"])
            self.assertEqual(len(result["candidates"]), 1)
            position = 0
            tokens = result["candidates"][0]["tokens"]
            for token in tokens:
                start, end = token["start"], token["end"]
                self.assertEqual(start, position)
                self.assertEqual(case["text"][start:end], token["surface"])
                self.assertEqual(token["support"] == 0, token["base_form"] is None)
                position = end
            self.assertEqual(position, len(case["text"]))
            predictions[case["record_id"]] = [[t["surface"], t["base_form"]] for t in tokens]
        return score_evaluation(cases, predictions)

    async def test_curriculum_learning_correction_and_restart_in_both_placements(self):
        corpus = load_curriculum()
        cases = corpus["evaluation"]
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                final_scores = last_state = None
                for restored in (False, True):
                    group = group_at(root, placement)
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("requester")
                        await client.bind(MEMORY_KEY, "memory", timeout=5)
                        await client.bind(COGNITION_KEY, "cognition", timeout=5)
                        await client.bind(COGNITION_JAPANESE_KEY, "cognition", timeout=5)
                        reading = await client.prepare(COGNITION_JAPANESE_KEY, timeout=5)
                        try:
                            last_case = corpus["correction"][-1]
                            if restored:
                                self.assertEqual(await self.assess(reading, cases), final_scores)
                                self.assertEqual(await reading.acall(
                                    "get_annotation", last_case["record_id"], timeout=5,
                                ), last_state)
                                continue
                            baseline = await self.assess(reading, cases)
                            self.assertEqual([baseline[key]["matched"] for key in baseline], [0, 0, 0])
                            for row in corpus["train"]:
                                saved = await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
                                self.assertIsInstance(saved, dict, repr(saved))
                                taught = await reading.acall(
                                    "teach", row["record_id"], annotation=row["tokens"], timeout=5,
                                )
                                self.assertIsInstance(taught, dict, repr(taught))
                            trained = await self.assess(reading, cases)
                            self.assertEqual(trained, {
                                "boundary": dict(matched=22, predicted=22, expected=22),
                                "base_form": dict(matched=24, predicted=24, expected=28),
                                "unknown": dict(matched=4, predicted=8, expected=4),
                            })
                            for row in corpus["correction"]:
                                record_id = row["record_id"]
                                saved = await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
                                initial = await reading.acall("teach", record_id, annotation=row["before"], timeout=5)
                                self.assertIsInstance(initial, dict, repr(initial))
                                corrected = await reading.acall(
                                    "correct", record_id, command_id=f"fix-{record_id}",
                                    expected_revision=0, annotation=row["after"], timeout=5,
                                )
                                self.assertEqual((corrected["status"], corrected["revision"]), ("applied", 1))
                                replay = await reading.acall(
                                    "correct", record_id, command_id=f"fix-{record_id}",
                                    expected_revision=0, annotation=row["after"], timeout=5,
                                )
                                self.assertEqual(replay, corrected)
                                stale = await reading.acall(
                                    "correct", record_id, command_id=f"stale-{record_id}",
                                    expected_revision=0, annotation=row["before"], timeout=5,
                                )
                                self.assertIsInstance(stale, OperationFailure)
                                self.assertEqual(stale.code, "cognition.revision_conflict")
                                last_state = await reading.acall("get_annotation", record_id, timeout=5)
                                self.assertEqual(last_state["annotation"], row["after"])
                                self.assertEqual(last_state["fingerprint"], initial["fingerprint"])
                                self.assertEqual(await client.invoke(
                                    MEMORY_KEY, "get", record_id, timeout=5,
                                ), saved)
                            final_scores = await self.assess(reading, cases)
                            self.assert_masks_match(final_scores)
                            self.assertGreater(
                                final_scores["base_form"]["matched"], trained["base_form"]["matched"],
                            )
                            forms = await reading.acall("inspect_form", "休んだ", "休む", timeout=5)
                            self.assertEqual(forms["support"], 1)
                            self.assertEqual(forms["evidence"], [{
                                "record_id": last_case["record_id"], "sequence": initial["sequence"],
                                "fingerprint": last_state["fingerprint"], "source_kind": "imagined",
                            }])
                            legacy = await client.invoke(COGNITION_KEY, "inspect", "猫", timeout=5)
                            self.assertFalse(legacy["known"])
                            for case in cases:
                                found = await client.invoke(MEMORY_KEY, "get", case["record_id"], timeout=5)
                                self.assertEqual(found.code, "memory.not_found")
                        finally:
                            await reading.close()
                    finally:
                        await runtime.stop()
                        self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))

    async def test_frame_limited_ranked_prefix_through_teacher_in_both_placements(self):
        forms = ("橋", "箸", "端")
        samples = [(i, {"tokens": ["はし"], "base_forms": [form]}) for i, form in enumerate(forms, 1)]
        full = segment(samples, "はし", 3, 65536)
        expected = dict(full, candidates=full["candidates"][:2], truncated=True)
        budget = result_frame_budget(expected)
        self.assertTrue(expected["ambiguous"])
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                group = group_at(Path(directory).resolve(), placement, result_budget=budget)
                group.register_module(
                    ModuleSpec("teacher", ModuleKind.ADAPTER, ("cognition",)),
                    ModuleAdvertisement("teacher", "1.13.0", (TEACHER_INPUT_CONTRACT,)),
                    "nymph_toolkit.adapters.teacher_input:factory", {"cognition_module_id": "cognition"}, placement,
                )
                runtime = Runtime(group)
                await runtime.start()
                try:
                    client = group.client("requester")
                    await client.bind(MEMORY_KEY, "memory", timeout=5)
                    await client.bind(TEACHER_INPUT_KEY, "teacher", timeout=5)
                    link = await client.prepare(TEACHER_INPUT_KEY, timeout=5)
                    try:
                        for index, form in enumerate(forms):
                            record_id = str(index)
                            row = {"record_id": record_id, "text": "はし", "source": "test:frame"}
                            await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
                            receipt = await link.acall("teach", record_id, annotation=[["はし", form]], timeout=5)
                            self.assertEqual(receipt["record_id"], record_id)
                        self.assertEqual(await link.acall("segment", "はし", timeout=5), expected)
                        self.assertEqual(await client.invoke(TEACHER_INPUT_KEY, "segment", "はし", timeout=5),
                                         expected)
                    finally:
                        await link.close()
                finally:
                    await runtime.stop()

    async def test_two_supported_base_forms_and_invalid_input_over_core(self):
        with tempfile.TemporaryDirectory() as directory:
            group = group_at(Path(directory).resolve(), Placement.LOCAL)
            runtime = Runtime(group)
            await runtime.start()
            try:
                client = group.client("requester")
                await client.bind(MEMORY_KEY, "memory", timeout=5)
                await client.bind(COGNITION_JAPANESE_KEY, "cognition", timeout=5)
                for marker, base_form in (("が", "居る"), ("も", "要る")):
                    row = {"record_id": marker, "text": "猫" + marker + "いる", "source": "fixture"}
                    saved = await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
                    self.assertIsInstance(saved, dict, repr(saved))
                    annotation = [["猫", "猫"], [marker, marker], ["いる", base_form]]
                    learned = await client.invoke(
                        COGNITION_JAPANESE_KEY, "teach", marker, annotation=annotation, timeout=5,
                    )
                    self.assertIsInstance(learned, dict, repr(learned))
                    repeated = await client.invoke(
                        COGNITION_JAPANESE_KEY, "teach", marker, annotation=annotation, timeout=5,
                    )
                    self.assertEqual(repeated, learned)
                segment = await client.invoke(COGNITION_JAPANESE_KEY, "segment", "いる", limit=1, timeout=5)
                self.assertTrue(segment["ambiguous"])
                self.assertEqual(segment["candidates"][0]["tokens"][0]["base_form"], "居る")
                fixed = [["猫", "猫"], ["も", "も"], ["いる", "居る"]]
                conflict = await client.invoke(
                    COGNITION_JAPANESE_KEY, "teach", "も", annotation=fixed, timeout=5,
                )
                self.assertEqual(conflict.code, "cognition.conflict")
                corrected = await client.invoke(
                    COGNITION_JAPANESE_KEY, "correct", "も", annotation=fixed,
                    command_id="base-form-only", expected_revision=0, timeout=5,
                )
                self.assertEqual((corrected["status"], corrected["revision"]), ("applied", 1))
                revised = await client.invoke(COGNITION_JAPANESE_KEY, "segment", "いる", timeout=5)
                self.assertFalse(revised["ambiguous"])
                self.assertEqual(revised["candidates"][0]["tokens"][0]["support"], 2)
                for text, limit in (("猫 がいる", 1), ("猫" * 22, 1), ("いる", True), ("いる", 4)):
                    invalid = await client.invoke(
                        COGNITION_JAPANESE_KEY, "segment", text, limit=limit, timeout=5,
                    )
                    self.assertIsInstance(invalid, OperationFailure)
                    self.assertEqual(invalid.code, "cognition.invalid")
            finally:
                await runtime.stop()

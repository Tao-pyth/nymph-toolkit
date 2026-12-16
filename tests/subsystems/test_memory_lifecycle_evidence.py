"""B18-02 Memory lifecycle keeps Cognition/Sleep evidence historical and explicit."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import closing
from datetime import timedelta
from pathlib import Path
import sqlite3
import tempfile
import unittest

from nymph_toolkit.contracts import (
    HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, OperationFailure,
    OperatingState, Placement, Usage,
)
from nymph_toolkit.contracts.cognition import COGNITION_CONTRACT, COGNITION_KEY
from nymph_toolkit.contracts.cognition_revision import COGNITION_REVISION_CONTRACT, COGNITION_REVISION_KEY
from nymph_toolkit.contracts.memory import (
    MEMORY_CONTRACT, MEMORY_KEY, MEMORY_LIFECYCLE_CONTRACT, MEMORY_LIFECYCLE_KEY,
    MEMORY_SEARCH_CONTRACT, MEMORY_SEARCH_KEY,
)
from nymph_toolkit.contracts.persona import PERSONA_CONTRACT, PERSONA_KEY
from nymph_toolkit.contracts.sleep import SLEEP_CONTRACT, SLEEP_KEY
from nymph_toolkit.core import FileStore, HybridGroup, Runtime


class Requester:
    def __init__(self, context):
        self.context = context

    async def start(self):
        await self.context.core.publish_usage(Usage(OperatingState.RUNNING, True, 0, 8))

    async def run(self):
        await asyncio.Event().wait()

    async def stop(self):
        pass


def requester_factory(context, config):
    return Requester(context)


def group_at(root, sleep_placement, provider_placement):
    group = HybridGroup(
        HybridSettings(10, 3, 30, 65536, 32, 4),
        FileStore(root / "core", root / "archive", retention=timedelta(days=1),
                  batch_size=16, flush_interval=.05),
    )
    modules = (
        ("memory", (), (MEMORY_CONTRACT, MEMORY_SEARCH_CONTRACT, MEMORY_LIFECYCLE_CONTRACT),
         "nymph_toolkit.subsystems.memory:factory",
         {"path": str(root / "memory.db"), "enable_search": True, "enable_lifecycle": True},
         provider_placement),
        ("cognition", ("memory",), (COGNITION_CONTRACT, COGNITION_REVISION_CONTRACT),
         "nymph_toolkit.subsystems.cognition:factory",
         {"path": str(root / "cognition.db"), "memory_module_id": "memory", "enable_revision": True},
         provider_placement),
        ("persona", (), (PERSONA_CONTRACT,), "nymph_toolkit.subsystems.persona:factory",
         {"path": str(root / "persona.db"), "initial_traits": {"curiosity": 500}}, provider_placement),
        ("sleep", ("memory", "cognition", "persona"), (SLEEP_CONTRACT,),
         "nymph_toolkit.subsystems.sleep:factory",
         {"path": str(root / "sleep.db"), "memory_module_id": "memory", "cognition_module_id": "cognition",
          "persona_module_id": "persona",
          "trait_rules": [{"concept": "sleep", "trait": "curiosity", "delta": 3}]},
         sleep_placement),
        ("requester", ("sleep",), (), __name__ + ":requester_factory", {}, Placement.LOCAL),
    )
    for name, dependencies, contracts, factory, config, placement in modules:
        group.register_module(
            ModuleSpec(name, ModuleKind.SUBSYSTEM, dependencies),
            ModuleAdvertisement(name, "1.18.0", contracts), factory, config, placement,
        )
    return group


class Calls:
    def __init__(self, group):
        self.group = group
        self.client = None

    async def start(self):
        self.client = self.group.client("requester")
        for key, provider in (
            (MEMORY_KEY, "memory"), (MEMORY_LIFECYCLE_KEY, "memory"), (MEMORY_SEARCH_KEY, "memory"),
            (COGNITION_KEY, "cognition"), (COGNITION_REVISION_KEY, "cognition"),
            (PERSONA_KEY, "persona"), (SLEEP_KEY, "sleep"),
        ):
            await self.client.bind(key, provider, timeout=5)

    async def __call__(self, key, operation, *args, **kwargs):
        return await self.client.invoke(key, operation, *args, timeout=10, **kwargs)


def record(record_id, content="猫は眠る"):
    return {
        "record_id": record_id, "kind": "experience", "content": content,
        "source_kind": "observed", "source": "fixture:derived-evidence",
        "occurred_at": "2026-12-02T22:00:00Z",
    }


class MemoryDerivedEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_supersede_forget_and_restart_preserve_historical_evidence(self):
        for sleep_placement, provider_placement in (
            (Placement.LOCAL, Placement.LOCAL), (Placement.LOCAL, Placement.PROCESS),
            (Placement.PROCESS, Placement.LOCAL), (Placement.PROCESS, Placement.PROCESS),
        ):
            with self.subTest(sleep=sleep_placement, providers=provider_placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                snapshot = None
                for restored in (False, True):
                    group = group_at(root, sleep_placement, provider_placement)
                    runtime, calls = Runtime(group), Calls(group)
                    await runtime.start()
                    try:
                        await calls.start()
                        if not restored:
                            self.assertIsInstance(await calls(MEMORY_KEY, "put", record("original")), dict)
                            learned = await calls(
                                COGNITION_KEY, "learn", "original",
                                tokens=["猫", "は", "眠る"], concepts=["sleep"],
                            )
                            self.assertIsInstance(learned, dict)
                            corrected = await calls(
                                COGNITION_REVISION_KEY, "correct", "original",
                                command_id="teach-fix", expected_revision=0,
                                tokens=["猫", "は", "眠る"], concepts=["sleep", "observed"],
                            )
                            self.assertEqual(corrected["revision"], 1)
                            original_revision = await calls(COGNITION_REVISION_KEY, "get_revision", "original")
                            original_model = await calls(COGNITION_KEY, "inspect", "猫")
                            first_cycle = await calls(
                                SLEEP_KEY, "cycle",
                                {"cycle_id": "before-change", "expected_revision": 0, "record_ids": ["original"]},
                            )
                            self.assertEqual(first_cycle["revision"], 1)
                            first_state = await calls(SLEEP_KEY, "state")
                            active = (await calls(MEMORY_LIFECYCLE_KEY, "references", ["original"]))["references"]
                            self.assertEqual(active[0]["state"], "active")

                            replaced = await calls(
                                MEMORY_LIFECYCLE_KEY, "supersede", "replace-original", "original",
                                record("replacement", "猫はよく眠る"),
                            )
                            self.assertEqual((replaced["status"], replaced["replacement_id"]),
                                             ("superseded", "replacement"))
                            states = (await calls(
                                MEMORY_LIFECYCLE_KEY, "references", ["original", "replacement"],
                            ))["references"]
                            self.assertEqual([item["state"] for item in states], ["superseded", "active"])
                            self.assertEqual((await calls(COGNITION_REVISION_KEY, "get_revision", "original")),
                                             original_revision)
                            rejected_learning = await calls(
                                COGNITION_KEY, "learn", "original",
                                tokens=["猫", "は", "眠る"], concepts=["sleep", "stale"],
                            )
                            self.assertIsInstance(rejected_learning, OperationFailure)
                            self.assertEqual(rejected_learning.code, "memory.inactive")
                            self.assertEqual(await calls(COGNITION_KEY, "inspect", "猫"), original_model)
                            self.assertEqual(await calls(COGNITION_REVISION_KEY, "get_revision", "original"),
                                             original_revision)
                            rejected_correction = await calls(
                                COGNITION_REVISION_KEY, "correct", "original",
                                command_id="late-fix", expected_revision=1,
                                tokens=["猫", "は", "眠った"], concepts=["sleep"],
                            )
                            self.assertIsInstance(rejected_correction, OperationFailure)
                            self.assertEqual(rejected_correction.code, "memory.inactive")
                            self.assertEqual(await calls(COGNITION_REVISION_KEY, "get_revision", "original"),
                                             original_revision)
                            with closing(sqlite3.connect(root / "cognition.db")) as connection:
                                receipt = connection.execute(
                                    "SELECT 1 FROM corrections WHERE command_id=?", ("late-fix",),
                                ).fetchone()
                            self.assertIsNone(receipt)
                            rejected_cycle = await calls(
                                SLEEP_KEY, "cycle",
                                {"cycle_id": "blocked-original", "expected_revision": 1, "record_ids": ["original"]},
                            )
                            self.assertIsInstance(rejected_cycle, OperationFailure)
                            self.assertEqual(rejected_cycle.code, "memory.inactive")
                            self.assertEqual((await calls(SLEEP_KEY, "get", "blocked-original")).code,
                                             "sleep.not_found")
                            self.assertEqual(await calls(SLEEP_KEY, "get", "before-change"), first_cycle)
                            self.assertEqual(await calls(SLEEP_KEY, "state"), first_state)
                            self.assertEqual((await calls(COGNITION_REVISION_KEY, "get_revision", "replacement")).code,
                                             "cognition.not_found")
                            no_annotation = await calls(
                                SLEEP_KEY, "cycle",
                                {"cycle_id": "blocked-replacement", "expected_revision": 1,
                                 "record_ids": ["replacement"]},
                            )
                            self.assertEqual(no_annotation.code, "cognition.not_found")
                            self.assertEqual((await calls(SLEEP_KEY, "get", "blocked-replacement")).code,
                                             "sleep.not_found")
                            self.assertEqual(await calls(SLEEP_KEY, "state"), first_state)

                            self.assertIsInstance(await calls(
                                COGNITION_KEY, "learn", "replacement",
                                tokens=["猫", "は", "よく", "眠る"], concepts=["sleep"],
                            ), dict)
                            second_cycle = await calls(
                                SLEEP_KEY, "cycle",
                                {"cycle_id": "after-explicit-teach", "expected_revision": 1,
                                 "record_ids": ["replacement"]},
                            )
                            self.assertEqual(second_cycle["revision"], 2)
                            second_state = await calls(SLEEP_KEY, "state")
                            forgotten = await calls(MEMORY_LIFECYCLE_KEY, "forget", "forget-replacement", "replacement")
                            self.assertEqual((forgotten["status"], forgotten["replacement_id"]), ("forgotten", None))
                            states = (await calls(
                                MEMORY_LIFECYCLE_KEY, "references", ["original", "replacement"],
                            ))["references"]
                            self.assertEqual([item["state"] for item in states], ["superseded", "forgotten"])
                            self.assertEqual((await calls(COGNITION_REVISION_KEY, "get_revision", "replacement"))["revision"], 0)
                            self.assertEqual(await calls(SLEEP_KEY, "get", "after-explicit-teach"), second_cycle)
                            rejected_after_forget = await calls(
                                SLEEP_KEY, "cycle",
                                {"cycle_id": "blocked-forgotten", "expected_revision": 2,
                                 "record_ids": ["replacement"]},
                            )
                            self.assertEqual(rejected_after_forget.code, "memory.inactive")
                            self.assertEqual((await calls(SLEEP_KEY, "get", "blocked-forgotten")).code,
                                             "sleep.not_found")
                            self.assertEqual(await calls(SLEEP_KEY, "state"), second_state)
                            self.assertEqual(await calls(MEMORY_SEARCH_KEY, "search", [["猫"]]), {"matches": []})
                            snapshot = (original_revision, first_cycle, first_state, second_cycle, second_state)
                        else:
                            original_revision, first_cycle, first_state, second_cycle, second_state = snapshot
                            self.assertEqual((await calls(
                                MEMORY_LIFECYCLE_KEY, "references", ["original", "replacement"],
                            ))["references"][0]["state"], "superseded")
                            states = (await calls(
                                MEMORY_LIFECYCLE_KEY, "references", ["original", "replacement"],
                            ))["references"]
                            self.assertEqual([item["state"] for item in states], ["superseded", "forgotten"])
                            self.assertEqual(await calls(COGNITION_REVISION_KEY, "get_revision", "original"),
                                             original_revision)
                            self.assertEqual((await calls(COGNITION_REVISION_KEY, "get_revision", "replacement"))["revision"], 0)
                            self.assertEqual(await calls(SLEEP_KEY, "get", "before-change"), first_cycle)
                            self.assertEqual(await calls(SLEEP_KEY, "get", "after-explicit-teach"), second_cycle)
                            self.assertEqual(await calls(SLEEP_KEY, "state"), second_state)
                            rejected_after_restart = await calls(
                                SLEEP_KEY, "cycle",
                                {"cycle_id": "blocked-after-restart", "expected_revision": 2,
                                 "record_ids": ["replacement"]},
                            )
                            self.assertEqual(rejected_after_restart.code, "memory.inactive")
                            self.assertEqual((await calls(SLEEP_KEY, "get", "blocked-after-restart")).code,
                                             "sleep.not_found")
                            self.assertEqual(await calls(SLEEP_KEY, "state"), second_state)
                    finally:
                        await runtime.stop()


if __name__ == "__main__":
    unittest.main()

"""Admission through two public providers in one Runtime (ADR 0053)."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from nymph_toolkit.contracts import ModuleAdvertisement, ModuleKind, ModuleSpec, OutcomeUnknown, Placement, TemporaryUnavailable
from nymph_toolkit.contracts.cognition import COGNITION_CONTRACT
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_CONTRACT
from nymph_toolkit.contracts.cognition_structure import COGNITION_STRUCTURE_CONTRACT
from nymph_toolkit.contracts.text_dialogue import COGNITION_DIALOGUE_CONTRACT, COGNITION_DIALOGUE_KEY, TEXT_DIALOGUE_KEY
from nymph_toolkit.core import Runtime
from nymph_toolkit.subsystems.cognition._japanese import JapaneseStore
from tests.subsystems.test_japanese_segmentation import group_at
from tests.subsystems.test_japanese_structure import load_cases


@asynccontextmanager
async def providers(first, second):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        predicates = load_cases()["predicates"]
        group = group_at(root, first, predicates=predicates, enable_dialogue=True)
        group.register_module(
            ModuleSpec("second", ModuleKind.SUBSYSTEM, ("memory",)),
            ModuleAdvertisement("second", "1.15.0", (
                COGNITION_CONTRACT, COGNITION_JAPANESE_CONTRACT, COGNITION_STRUCTURE_CONTRACT,
                COGNITION_DIALOGUE_CONTRACT,
            )), "nymph_toolkit.subsystems.cognition:factory",
            {"path": str(root / "second.db"), "japanese_path": str(root / "second-ja.db"),
             "memory_module_id": "memory", "japanese_predicates": predicates, "enable_japanese_dialogue": True},
            second,
        )
        runtime = Runtime(group)
        try:
            await runtime.start()
            client = group.client("requester")
            # The first path goes through the adapter. The second calls Cognition
            # directly so an adapter-local count cannot satisfy this regression.
            await client.bind(TEXT_DIALOGUE_KEY, "dialogue", timeout=5)
            await client.bind(COGNITION_DIALOGUE_KEY, "second", timeout=5)
            left = await client.prepare(TEXT_DIALOGUE_KEY, timeout=5)
            try:
                right = await client.prepare(COGNITION_DIALOGUE_KEY, timeout=5)
                try:
                    yield group, left, right
                finally:
                    await right.close()
            finally:
                await left.close()
        finally:
            await runtime.stop()
        assert all(group.process(name).cleanup_confirmed for name in group.modules)


async def send(link, ident, turn=1, text="何をした？"):
    return await link.acall("submit_turn", ident, turn=turn, text=text, timeout=10)


class DialogueCapacityTests(unittest.IsolatedAsyncioTestCase):
    async def test_simultaneous_last_slot_in_local_process_and_mixed_placements(self):
        for first, second in ((Placement.LOCAL, Placement.LOCAL), (Placement.PROCESS, Placement.PROCESS),
                              (Placement.LOCAL, Placement.PROCESS)):
            with self.subTest(first=first, second=second):
                async with providers(first, second) as (group, left, right):
                    self.assertEqual((await send(left, "shared"))["reason"], "no_evidence")
                    self.assertEqual((await send(right, "shared", text="その人は何をした？"))["reason"], "no_reference")
                    for index in range(61):
                        self.assertEqual((await send(left, str(index)))["turn"], 1)
                    # Permit neither claim until both providers have prepared a
                    # receipt. Scheduling or machine speed cannot mask the race.
                    barrier = asyncio.Barrier(2)
                    dispatch = group._core

                    async def race(owner, operation, payload):
                        if operation == "runtime_slot" and payload[2] == "claim":
                            await asyncio.wait_for(barrier.wait(), 5)
                        return await dispatch(owner, operation, payload)

                    with patch.object(group, "_core", race):
                        results = await asyncio.gather(send(left, "left"), send(right, "right"))
                    self.assertCountEqual([getattr(r, "code", None) for r in results], [None, "dialogue.capacity"])
                    for link, ident, result in zip((left, right), ("left", "right"), results, strict=True):
                        self.assertEqual((await send(link, "new")).code, "dialogue.capacity")
                        if isinstance(result, dict):
                            self.assertEqual(await send(link, ident), result)
                            self.assertEqual((await send(link, ident, 2))["turn"], 2)
                        else:
                            self.assertEqual((await send(link, ident, 2)).code, "dialogue.turn_conflict")

    async def test_failed_interpretation_and_uncertain_claim_with_independent_runtimes(self):
        async with providers(Placement.LOCAL, Placement.LOCAL) as (group, left, right):
            for index in range(63):
                self.assertEqual((await send(left, str(index)))["turn"], 1)
            with patch.object(JapaneseStore, "_segment", side_effect=sqlite3.OperationalError("injected read failure")):
                self.assertEqual((await send(left, "failed", text="猫が食べた")).code, "cognition.storage")
            self.assertEqual((await send(left, "failed", 2)).code, "dialogue.turn_conflict")
            dispatch = group._core
            claims = []

            async def lose_unprocessed_claim(owner, operation, payload):
                if operation == "runtime_slot" and payload[2] == "claim":
                    raise OutcomeUnknown("unprocessed-management-request")
                return await dispatch(owner, operation, payload)

            with patch.object(group, "_core", lose_unprocessed_claim):
                refused = await send(right, "unprocessed")
                self.assertIsInstance(refused, TemporaryUnavailable)
            self.assertEqual((await send(right, "unprocessed", 2)).code, "dialogue.turn_conflict")

            async def lose_claim_reply(owner, operation, payload):
                result = await dispatch(owner, operation, payload)
                if operation == "runtime_slot" and payload[2] == "claim":
                    claims.append(result)
                    raise OutcomeUnknown("lost-management-reply")
                return result

            with patch.object(group, "_core", lose_claim_reply):
                receipt = await send(right, "last")
                self.assertEqual((await send(left, "after")).code, "dialogue.capacity")
                self.assertEqual(await send(right, "last"), receipt)
            self.assertEqual(claims, [True])
            async with providers(Placement.LOCAL, Placement.LOCAL) as (_, independent, _):
                self.assertEqual((await send(independent, "0", text="その人は何をした？"))["reason"], "no_reference")
                self.assertEqual((await send(left, "0"))["reason"], "no_evidence")

    async def test_uncertain_claim_survives_an_unavailable_ownership_query(self):
        async with providers(Placement.LOCAL, Placement.LOCAL) as (group, _, right):
            dispatch = group._core
            calls = []

            async def lose_both_replies(owner, operation, payload):
                result = await dispatch(owner, operation, payload)
                if operation == "runtime_slot" and payload[2] in ("claim", "owns"):
                    calls.append(payload[2])
                    raise OutcomeUnknown("lost-management-reply")
                return result

            with patch.object(group, "_core", lose_both_replies):
                with self.assertRaises(OutcomeUnknown):
                    await send(right, "uncertain")
            self.assertEqual(calls, ["claim", "owns"])
            # Turn 2 succeeds only if the pending first turn was reconciled.
            self.assertEqual((await send(right, "uncertain", 2))["turn"], 2)

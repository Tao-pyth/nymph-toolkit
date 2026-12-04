"""Admission through two public providers in one Runtime (ADR 0053)."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from nymph_toolkit.contracts import (
    ModuleAdvertisement, ModuleKind, ModuleSpec, OutcomeUnknown, Placement, ProtocolError, TemporaryUnavailable,
)
from nymph_toolkit.contracts.cognition import COGNITION_CONTRACT
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_CONTRACT
from nymph_toolkit.contracts.cognition_structure import COGNITION_STRUCTURE_CONTRACT
from nymph_toolkit.contracts.text_dialogue import (
    COGNITION_DIALOGUE_CONTRACT, COGNITION_DIALOGUE_KEY, TEXT_DIALOGUE_CONTRACT, TEXT_DIALOGUE_KEY,
)
from nymph_toolkit.core import Runtime
from nymph_toolkit.subsystems.cognition import factory
from nymph_toolkit.subsystems.cognition._japanese import JapaneseStore
from tests.subsystems.test_japanese_segmentation import group_at
from tests.subsystems.test_japanese_structure import load_cases


def short_management_deadline(context, config):
    # Only the slot control channel uses this deadline. The real child and
    # the outer data caller retain their normal startup and call timeouts.
    context.runtime_slots._request = partial(context.core._request, timeout=.25)
    return factory(context, config)


@asynccontextmanager
async def providers(first, second, *, sibling=False, short_deadline=False):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        predicates = load_cases()["predicates"]
        group = group_at(root, first, predicates=predicates, enable_dialogue=True)
        if short_deadline:
            # Instrument the already registered first provider as well, so the
            # real text adapter sees the same control deadlines as a direct link.
            group.modules["cognition"].factory = __name__ + ":short_management_deadline"
        group.register_module(
            ModuleSpec("second", ModuleKind.SUBSYSTEM, ("memory",)),
            ModuleAdvertisement("second", "1.15.0", (
                COGNITION_CONTRACT, COGNITION_JAPANESE_CONTRACT, COGNITION_STRUCTURE_CONTRACT,
                COGNITION_DIALOGUE_CONTRACT,
            )), (__name__ + ":short_management_deadline" if short_deadline else "nymph_toolkit.subsystems.cognition:factory"),
            {"path": str(root / "second.db"), "japanese_path": str(root / "second-ja.db"),
             "memory_module_id": "memory", "japanese_predicates": predicates, "enable_japanese_dialogue": True},
            second,
        )
        if sibling:
            group.register_module(
                ModuleSpec("sibling", ModuleKind.ADAPTER, ("cognition",)),
                ModuleAdvertisement("sibling", "1.15.0", (TEXT_DIALOGUE_CONTRACT,)),
                "nymph_toolkit.adapters.text_dialogue:factory", {"cognition_module_id": "cognition"}, Placement.LOCAL,
            )
            group.register_module(
                ModuleSpec("reader", ModuleKind.SUBSYSTEM, ("sibling",)),
                ModuleAdvertisement("reader", "test-1", ()), "examples.interaction_setup:requester_factory",
                {}, Placement.LOCAL,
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
                async with providers(first, second, sibling=True) as (group, left, right):
                    original = await send(left, "shared")
                    self.assertEqual(original["reason"], "no_evidence")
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
                    # A second adapter bound to the same Cognition recovers its
                    # receipt even at capacity. It does not create a new owner.
                    reader = group.client("reader")
                    await reader.bind(TEXT_DIALOGUE_KEY, "sibling", timeout=5)
                    sibling = await reader.prepare(TEXT_DIALOGUE_KEY, timeout=5)
                    try:
                        self.assertEqual(await send(sibling, "shared"), original)
                        continued = await send(sibling, "shared", 2)
                        self.assertEqual((continued["turn"], continued["reason"]), (2, "no_evidence"))
                        self.assertEqual(await send(left, "shared", 2), continued)
                        self.assertEqual((await send(sibling, "unrelated")).code, "dialogue.capacity")
                    finally:
                        await sibling.close()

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
        for placement in Placement:
            with self.subTest(placement=placement):
                async with providers(Placement.LOCAL, placement, short_deadline=True) as (group, _, right):
                    dispatch = group._core
                    calls = []

                    async def lose_both_replies(owner, operation, payload):
                        result = await dispatch(owner, operation, payload)
                        if operation == "runtime_slot" and payload[2] in ("claim", "owns"):
                            calls.append(payload[2])
                            if len(calls) <= 2:
                                await asyncio.Event().wait()  # cancelled by the actual management deadline
                        return result

                    with patch.object(group, "_core", lose_both_replies):
                        receipt = await send(right, "uncertain")
                    self.assertEqual(calls, ["claim", "owns", "owns"])
                    self.assertEqual(await send(right, "uncertain"), receipt)
                    self.assertEqual((await send(right, "uncertain", 2))["turn"], 2)

    async def test_stopped_runtime_rejects_a_retained_local_capability(self):
        async with providers(Placement.LOCAL, Placement.LOCAL) as (group, _, _):
            slots = group.local_nodes["second"].context.runtime_slots
        with self.assertRaisesRegex(ProtocolError, "stopped"):
            await slots.claim(COGNITION_DIALOGUE_KEY, 64, "after-stop")

    async def check_caller_deadline(self, group, link):
        dispatch = group._core
        confirming, resume = asyncio.Event(), asyncio.Event()
        deadline = asyncio.timeout(None)

        async def hold_confirmation(owner, operation, payload):
            result = await dispatch(owner, operation, payload)
            if operation == "runtime_slot" and payload[2] == "claim":
                await asyncio.Event().wait()
            if operation == "runtime_slot" and payload[2] == "owns":
                confirming.set()
                await resume.wait()
            return result

        async def first_turn():
            async with deadline:
                return await send(link, "detached")

        with patch.object(group, "_core", hold_confirmation):
            call = asyncio.create_task(first_turn())
            try:
                await asyncio.wait_for(confirming.wait(), 4)
                # Expire the caller's deadline only after its turn is owned.
                # Keep the provider blocked until the caller has actually left.
                deadline.reschedule(asyncio.get_running_loop().time())
                done, _ = await asyncio.wait([call], timeout=2)
                self.assertIn(call, done)
                with self.assertRaises(TimeoutError):
                    await call
            finally:
                resume.set()
                await asyncio.gather(call, return_exceptions=True)
            async with asyncio.timeout(5):
                while isinstance(reply := await send(link, "detached", 2), TemporaryUnavailable):
                    await asyncio.sleep(.02)
            self.assertEqual(reply["turn"], 2)

    async def test_data_caller_can_leave_during_an_uncertain_claim(self):
        for placement in Placement:
            with self.subTest(placement=placement):
                async with providers(placement, placement, short_deadline=True) as (group, adapter, direct):
                    await self.check_caller_deadline(group, adapter)
                    await self.check_caller_deadline(group, direct)

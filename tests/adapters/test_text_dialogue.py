"""B15-01 uses held-out utterances through the public text dialogue contract."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from unittest.mock import patch

from nymph_toolkit.contracts import OutcomeUnknown, Placement
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.contracts.text_dialogue import COGNITION_DIALOGUE_KEY, TEXT_DIALOGUE_KEY
from nymph_toolkit.core import Runtime
from nymph_toolkit.subsystems.cognition import factory
from nymph_toolkit.subsystems.cognition._dialogue import Dialogue, MAX_CONVERSATIONS
from tests.subsystems.test_japanese_segmentation import group_at, original
from tests.subsystems.test_japanese_structure import load_cases

CAT = {"turn": 1, "text": "虫を猫が食べた", "actor": "猫", "target": "虫",
       "action": "食べる", "tense": "past", "negated": False}
BIRD = {"turn": 3, "text": "鳥は紙を食べなかった", "actor": "鳥", "target": "紙",
        "action": "食べる", "tense": "past", "negated": True}
DOG = {"turn": 2, "text": "犬は石を拾わない", "actor": "犬", "target": "石",
       "action": "拾う", "tense": "nonpast", "negated": True}


class TextDialogueTests(unittest.IsolatedAsyncioTestCase):
    async def teach_corpus(self, client, corpus):
        await client.bind(MEMORY_KEY, "memory", timeout=5)
        await client.bind(COGNITION_JAPANESE_KEY, "cognition", timeout=5)
        for row in corpus["training"]:
            stored = await client.invoke(MEMORY_KEY, "put", original(row), timeout=5)
            self.assertIsInstance(stored, dict, repr(stored))
            taught = await client.invoke(
                COGNITION_JAPANESE_KEY, "teach", row["record_id"],
                annotation=row["annotation"], timeout=5,
            )
            self.assertIsInstance(taught, dict, repr(taught))

    async def validate_conversations(self, client):
        link = await client.prepare(TEXT_DIALOGUE_KEY, timeout=5)
        try:
            async def send(conversation, turn, text):
                result = await link.acall("submit_turn", conversation, turn=turn, text=text, timeout=10)
                if isinstance(result, dict):
                    self.assertEqual((result["conversation_id"], result["turn"]), (conversation, turn))
                return result

            result = await send("first", 1, CAT["text"])
            self.assertEqual((result["status"], result["evidence"]), ("acknowledged", CAT))
            self.assertEqual(await send("first", 1, CAT["text"]), result)
            self.assertEqual((await send("first", 1, BIRD["text"])).code, "dialogue.turn_conflict")
            self.assertEqual((await send("first", 3, BIRD["text"])).code, "dialogue.turn_conflict")
            self.assertEqual((await send("first", True, "何をした？")).code, "dialogue.invalid")
            self.assertEqual((await send("first", 25, "何をした？")).code, "dialogue.invalid")
            self.assertEqual((await send("first", 2, "長" * 100)).code, "dialogue.invalid")
            unique = await send("first", 2, "何をした？")
            self.assertEqual((unique["status"], unique["evidence"]), ("answered", CAT))
            self.assertIn(CAT["text"], unique["reply"])

            isolated = await send("other", 1, "その人は何をした？")
            self.assertEqual((isolated["status"], isolated["reason"]), ("insufficient_evidence", "no_reference"))
            self.assertEqual((await send("other", 2, DOG["text"]))["evidence"], DOG)
            self.assertEqual((await send("other", 3, "何をする？"))["evidence"], DOG)
            self.assertEqual((await send("other", 4, "何をした？"))["reason"], "no_evidence")

            self.assertEqual((await send("first", 3, BIRD["text"]))["evidence"], BIRD)
            ambiguous = await send("first", 4, "何をした？")
            self.assertEqual(ambiguous["status"], "clarify")
            self.assertEqual(ambiguous["choices"], [{"number": 1, **CAT}, {"number": 2, **BIRD}])
            wrong = await send("first", 5, "3番")
            self.assertEqual((wrong["status"], wrong["choices"]), ("clarify", ambiguous["choices"]))
            self.assertEqual((await send("first", 6, "その人は何をした？"))["choices"], ambiguous["choices"])
            confirmed = await send("first", 7, "2番")
            self.assertEqual((confirmed["status"], confirmed["evidence"]), ("answered", BIRD))
            self.assertIn(BIRD["text"], confirmed["reply"])
            self.assertEqual((await send("first", 8, "誰がそれをした？"))["evidence"], BIRD)
            self.assertEqual((await send("first", 9, "その人は何をした？"))["evidence"], BIRD)
            unknown = await send("first", 10, "山羊が魚を食べる")
            self.assertEqual(unknown["status"], "insufficient_evidence")
            self.assertEqual((await send("first", 11, "その人は何をした？"))["evidence"], BIRD)

            latest = dict(CAT, turn=12)
            self.assertEqual((await send("first", 12, CAT["text"]))["evidence"], latest)
            for turn in range(13, 25):
                reply = await send("first", turn, "誰がそれをした？")
                self.assertEqual((reply["status"], reply["evidence"]), ("answered", latest))
            self.assertEqual(await send("first", 24, "誰がそれをした？"), reply)
            self.assertEqual((await send("first", 25, "何をした？")).code, "dialogue.invalid")
        finally:
            await link.close()

    async def test_turns_are_separated_and_confirmed_in_both_placements(self):
        corpus = load_cases()
        held_out = {entry["text"] for entry in (CAT, BIRD, DOG)}
        self.assertFalse(held_out & {row["text"] for row in corpus["training"]})
        for placement in Placement:
            with self.subTest(placement=placement), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                for restored in (False, True):
                    group = group_at(root, placement, predicates=corpus["predicates"], enable_dialogue=True)
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("requester")
                        await client.bind(TEXT_DIALOGUE_KEY, "dialogue", timeout=5)
                        if restored:
                            result = await client.invoke(
                                TEXT_DIALOGUE_KEY, "submit_turn", "first", turn=12, text="何をした？", timeout=10,
                            )
                            self.assertEqual(result.code, "dialogue.turn_conflict")
                            result = await client.invoke(
                                TEXT_DIALOGUE_KEY, "submit_turn", "first", turn=1, text="何をした？", timeout=10,
                            )
                            self.assertEqual(result["reason"], "no_evidence")
                            result = await client.invoke(
                                TEXT_DIALOGUE_KEY, "submit_turn", "first", turn=2, text=CAT["text"], timeout=10,
                            )
                            self.assertEqual(result["evidence"], dict(CAT, turn=2))
                        else:
                            await self.teach_corpus(client, corpus)
                            await self.validate_conversations(client)
                    finally:
                        await runtime.stop()
                    self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))


    async def test_cancelled_or_lost_reply_after_turn_is_reconciled_without_an_automatic_retry(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        corpus = load_cases()
        group = group_at(root, Placement.LOCAL, predicates=corpus["predicates"], enable_dialogue=True)
        runtime = Runtime(group)
        self.addAsyncCleanup(runtime.stop)
        await runtime.start()
        client = group.client("requester")
        await self.teach_corpus(client, corpus)
        await client.bind(TEXT_DIALOGUE_KEY, "dialogue", timeout=5)
        dialogue = await client.prepare(TEXT_DIALOGUE_KEY, timeout=5)
        self.addAsyncCleanup(dialogue.close)
        acall = type(dialogue).acall
        for outcome in ("cancelled", "lost"):
            with self.subTest(outcome=outcome):
                accepted, release_reply = asyncio.Event(), asyncio.Event()
                receipts = []

                async def delay_first_reply(link, operation, *args, **kwargs):
                    result = await acall(link, operation, *args, **kwargs)
                    if link is not dialogue and operation == "submit_turn":
                        receipts.append(result)
                        if len(receipts) == 1:
                            # Cognition already owns the turn when the caller stops waiting.
                            accepted.set()
                            await release_reply.wait()
                            if outcome == "lost":
                                raise OutcomeUnknown("test-dialogue-reply")
                    return result

                with patch.object(type(dialogue), "acall", delay_first_reply):
                    request = asyncio.create_task(dialogue.acall(
                        "submit_turn", outcome, turn=1, text=CAT["text"], timeout=10,
                    ))
                    try:
                        await asyncio.wait_for(accepted.wait(), 5)
                        if outcome == "cancelled":
                            request.cancel()
                    finally:
                        release_reply.set()
                    error = asyncio.CancelledError if outcome == "cancelled" else OutcomeUnknown
                    with self.assertRaises(error):
                        await request
                    self.assertEqual(len(receipts), 1)
                    recovered = await dialogue.acall("submit_turn", outcome, turn=1, text=CAT["text"], timeout=10)
                    self.assertEqual(receipts, [recovered, recovered])
                    self.assertEqual(recovered["evidence"], CAT)
                    reply = await dialogue.acall("submit_turn", outcome, turn=2, text="何をした？", timeout=10)
                    self.assertEqual((reply["status"], reply["evidence"]), ("answered", CAT))


class TextDialogueConfigurationTests(unittest.TestCase):
    def test_optional_setting_preserves_prior_advertisement(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = {"path": str(Path(directory).resolve() / "model.db"), "memory_module_id": "memory"}
            keys = []
            context = SimpleNamespace(
                settings=SimpleNamespace(max_frame_bytes=65536), provide=lambda key, _: keys.append(key),
            )
            factory(context, settings)
            self.assertNotIn(COGNITION_DIALOGUE_KEY, keys)
            with self.assertRaisesRegex(ValueError, "requires japanese_predicates"):
                factory(context, dict(settings, enable_japanese_dialogue=True))

    def test_capacity_preserves_current_receipt_and_its_snapshot(self):
        dialogue = Dialogue()
        for index in range(MAX_CONVERSATIONS):
            old = dialogue.submit(str(index), 1, "何をした？", None)
            old["reason"] = "caller mutation"
        self.assertEqual(dialogue.submit("overflow", 1, "何をした？", None).code, "dialogue.capacity")
        self.assertEqual(dialogue.submit("0", 1, "何をした？", None)["reason"], "no_evidence")
        self.assertEqual(dialogue.submit("0", 2, "何をした？", None)["turn"], 2)

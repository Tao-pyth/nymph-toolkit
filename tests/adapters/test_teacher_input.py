"""B13-02 uses the teacher boundary with an existing Memory record."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from examples.interaction_setup import group_at
from nymph_toolkit.contracts import OperationFailure, OutcomeUnknown, Placement
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.contracts.teacher_input import TEACHER_INPUT_KEY
from nymph_toolkit.contracts.text_interaction import TEXT_INTERACTION_KEY
from nymph_toolkit.core import Runtime

ORIGINAL = {
    "record_id": "lesson", "kind": "knowledge", "content": "犬が走った",
    "source_kind": "imagined", "source": "test:teacher-input",
    "occurred_at": "2026-12-03T00:00:00Z",
}
BEFORE = [["犬が", "犬が"], ["走った", "走る"]]
AFTER = [["犬", "犬"], ["が", "が"], ["走った", "走る"]]
CORRECTION = {"command_id": "fix", "expected_revision": 0, "annotation": AFTER}


class TeacherInputIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_teaching_and_two_routes_with_existing_old_text_operations(self):
        for adapter_placement in Placement:
            for storage_placement in Placement:
                with (
                    self.subTest(adapter=adapter_placement, storage=storage_placement),
                    tempfile.TemporaryDirectory() as directory,
                ):
                    group = group_at(
                        Path(directory).resolve(), inputs=adapter_placement,
                        storage=storage_placement, enable_teacher=True,
                    )
                    runtime = Runtime(group)
                    await runtime.start()
                    try:
                        client = group.client("requester")
                        for key, provider in ((TEACHER_INPUT_KEY, "teacher"),
                                              (TEXT_INTERACTION_KEY, "text"), (MEMORY_KEY, "memory")):
                            await client.bind(key, provider, timeout=5)
                        original = await client.invoke(TEXT_INTERACTION_KEY, "observe", ORIGINAL, timeout=5)
                        self.assertIsInstance(original, dict, repr(original))
                        old = await client.invoke(
                            TEXT_INTERACTION_KEY, "learn", "lesson",
                            tokens=["犬", "が", "走った"], concepts=["old"], timeout=5,
                        )
                        self.assertIsInstance(old, dict, repr(old))
                        teacher = await client.prepare(TEACHER_INPUT_KEY, timeout=5)
                        try:
                            receipt = await teacher.acall("teach", "lesson", annotation=BEFORE, timeout=5)
                            self.assertEqual(receipt["fingerprint"], old["fingerprint"])
                            corrected = await teacher.acall("correct", "lesson", timeout=5, **CORRECTION)
                            replay = await client.invoke(
                                TEACHER_INPUT_KEY, "correct", "lesson", timeout=5, **CORRECTION,
                            )
                            self.assertEqual(corrected, replay)
                            self.assertEqual(corrected["revision"], 1)
                            rejected = await teacher.acall(
                                "correct", "lesson", command_id="old", expected_revision=0,
                                annotation=BEFORE, timeout=5,
                            )
                            self.assertIsInstance(rejected, OperationFailure)
                            self.assertEqual(rejected.code, "cognition.revision_conflict")
                            current = await teacher.acall("get_annotation", "lesson", timeout=5)
                            self.assertEqual(current["annotation"], AFTER)
                            self.assertEqual(current["source_kind"], "imagined")
                            reading = await teacher.acall("segment", "猫が走った", limit=1, timeout=5)
                            self.assertEqual(reading["candidates"][0]["tokens"][-1]["base_form"], "走る")
                            found = await teacher.acall("inspect_form", "走った", "走る", timeout=5)
                            self.assertEqual(found["evidence"][0]["record_id"], "lesson")
                            missing = await teacher.acall("teach", "missing", annotation=AFTER, timeout=5)
                            self.assertIsInstance(missing, OperationFailure)
                            self.assertEqual(missing.code, "memory.not_found")
                            failure = await teacher.acall("teach", "lesson", annotation=[], timeout=5)
                            self.assertIsInstance(failure, OperationFailure)
                            self.assertEqual(failure.code, "cognition.invalid")
                        finally:
                            await teacher.close()

                        old_revision = await client.invoke(TEXT_INTERACTION_KEY, "get_revision", "lesson", timeout=5)
                        self.assertEqual((old_revision["revision"], old_revision["concepts"]), (0, ["old"]))
                        legacy_result = await client.invoke(
                            TEXT_INTERACTION_KEY, "correct", "lesson", command_id="old-path",
                            expected_revision=0, tokens=["犬が", "走った"], concepts=["separate"], timeout=5,
                        )
                        self.assertEqual(legacy_result["revision"], 1)
                        stat = await client.invoke(TEXT_INTERACTION_KEY, "inspect", "犬が", timeout=5)
                        self.assertEqual(stat["concepts"][0]["label"], "separate")
                        self.assertEqual(await client.invoke(
                            MEMORY_KEY, "get", "lesson", timeout=5,
                        ), original)
                    finally:
                        await runtime.stop()
                    self.assertTrue(all(group.process(name).cleanup_confirmed for name in group.modules))


    async def test_uncertain_and_cancelled_corrections_can_be_read_without_replay(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        group = group_at(Path(directory).resolve(), storage=Placement.LOCAL, enable_teacher=True)
        runtime = Runtime(group)
        await runtime.start()
        self.addAsyncCleanup(runtime.stop)
        client = group.client("requester")
        await client.bind(MEMORY_KEY, "memory", timeout=5)
        await client.bind(TEACHER_INPUT_KEY, "teacher", timeout=5)
        teacher = await client.prepare(TEACHER_INPUT_KEY, timeout=5)
        self.addAsyncCleanup(teacher.close)
        # Hold the Cognition reply after the real SQLite commit. Queries,
        # admission, Core recovery and the teacher adapter still run normally.
        acall = type(teacher).acall
        for mode in ("cancel", "lost"):
            with self.subTest(mode=mode):
                saved = await client.invoke(MEMORY_KEY, "put", dict(ORIGINAL, record_id=mode), timeout=5)
                taught = await teacher.acall("teach", mode, annotation=BEFORE, timeout=5)
                committed, release_reply = asyncio.Event(), asyncio.Event()
                writes = []

                async def delayed_reply(link, operation, *args, **kwargs):
                    value = await acall(link, operation, *args, **kwargs)
                    if operation == "correct" and link is not teacher:
                        writes.append(value)
                        committed.set()
                        await release_reply.wait()
                        if mode == "lost":
                            raise OutcomeUnknown("test-reply")
                    return value

                with patch.object(type(teacher), "acall", delayed_reply):
                    request = asyncio.create_task(teacher.acall(
                        "correct", mode, command_id=mode, expected_revision=0, annotation=AFTER, timeout=5,
                    ))
                    try:
                        await asyncio.wait_for(committed.wait(), 5)
                        if mode == "cancel":
                            request.cancel()
                    finally:
                        release_reply.set()
                    with self.assertRaises(asyncio.CancelledError if mode == "cancel" else OutcomeUnknown):
                        await request
                    current = await teacher.acall("get_annotation", mode, timeout=5)
                    self.assertEqual([(row["command_id"], row["revision"]) for row in writes], [(mode, 1)])
                    self.assertEqual((current["revision"], current["annotation"]), (1, AFTER))
                    self.assertEqual((current["record_id"], current["fingerprint"]), (mode, taught["fingerprint"]))
                    self.assertEqual(await client.invoke(MEMORY_KEY, "get", mode, timeout=5), saved)


class TeacherInputConsoleTests(unittest.TestCase):
    def lines(self, example, directory, commands):
        result = subprocess.run(
            [sys.executable, "-W", "error", f"examples/{example}.py",
             "--interactive", "--data-dir", directory],
            input="\n".join(json.dumps(cmd, ensure_ascii=True) for cmd in commands) + "\n",
            encoding="utf-8", capture_output=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), len(commands))
        return rows

    def test_submits_annotation_and_reopens_after_eof(self):
        with tempfile.TemporaryDirectory() as directory:
            stored, = self.lines("text_interaction_demo", directory, [
                {"operation": "observe", "args": [ORIGINAL]},
            ])
            self.assertEqual(stored["record_id"], "lesson")
            corrected = {"operation": "correct", "args": ["lesson"], "kwargs": CORRECTION}
            query = {"operation": "get_annotation", "args": ["lesson"]}
            taught, receipt, invalid, form = self.lines("teacher_input_demo", directory, [
                {"operation": "teach", "args": ["lesson"], "kwargs": {"annotation": BEFORE}},
                corrected,
                {"operation": "observe", "args": [ORIGINAL]},
                {"operation": "inspect_form", "args": ["走った", "走る"]},
            ])
            self.assertEqual(receipt["revision"], 1)
            self.assertEqual(invalid["error"], "ValueError")
            self.assertEqual(form["evidence"][0]["fingerprint"], taught["fingerprint"])
            replay, restarted = self.lines("teacher_input_demo", directory, [corrected, query])
            self.assertEqual(replay, receipt)
            self.assertEqual(restarted["annotation"], AFTER)
            self.assertEqual(restarted["revision"], 1)

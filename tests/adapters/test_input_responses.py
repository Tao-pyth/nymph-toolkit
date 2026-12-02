"""Offline checks for the bounded, non-storing Responses API request."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import asynccontextmanager
import json
import unittest

from nymph_toolkit.adapters.input_candidate._responses import prepare_with_responses


class _Transport:
    def __init__(self, body):
        self.body = body
        self.headers = {}
        self.calls = []
        self.released = []
        self.reading = asyncio.Event()

    @asynccontextmanager
    async def client(self, **options):
        self.options = options
        try:
            yield self
        finally:
            self.released.append("client")

    @asynccontextmanager
    async def stream(self, method, url, **message):
        self.calls.append((method, url, message))
        try:
            yield self
        finally:
            self.released.append("response")

    def raise_for_status(self):
        pass

    async def aiter_raw(self, *, chunk_size):
        self.reading.set()
        if self.body is None:
            await asyncio.Event().wait()
        for offset in range(0, len(self.body), chunk_size):
            yield self.body[offset:offset + chunk_size]


def _body(text, *, status="completed", part="output_text"):
    data = {"status": status, "output": [
        {"type": "reasoning"},
        {"type": "message", "role": "assistant", "status": "completed",
         "content": [{"type": part, "text": text}]},
    ]}
    return json.dumps(data).encode()


class ResponsesTransportTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, transport, operation="extract"):
        return await prepare_with_responses(key="dummy-key", model_id="test-model", operation=operation,
                                            content="Synthetic input", client_factory=transport.client)

    async def test_uses_one_non_storing_request_with_strict_output(self):
        candidate = {"content": "result", "kind": None, "source_kind": None}
        transport = _Transport(_body(json.dumps(candidate)))
        self.assertEqual(await self.request(transport), candidate)
        self.assertEqual(transport.options, {"timeout": None, "trust_env": False, "follow_redirects": False})
        self.assertEqual(len(transport.calls), 1)
        method, url, message = transport.calls[0]
        self.assertEqual((method, url), ("POST", "https://api.openai.com/v1/responses"))
        self.assertEqual(message["headers"]["Authorization"], "Bearer dummy-key")
        request = message["json"]
        self.assertEqual(request["input"], "Synthetic input")
        self.assertEqual(request["model"], "test-model")
        self.assertEqual(request["tools"], [])
        self.assertFalse(request["store"])
        self.assertFalse(request["stream"])
        self.assertTrue(request["text"]["format"]["strict"])
        self.assertNotIn("dummy-key", repr(request))
        self.assertEqual(transport.released, ["response", "client"])

    async def test_both_operations_instruct_model_to_state_conflicts(self):
        candidate = {"content": "result", "kind": None, "source_kind": None}
        for operation in ("extract", "summarize"):
            with self.subTest(operation=operation):
                transport = _Transport(_body(json.dumps(candidate)))
                await self.request(transport, operation)
                instructions = transport.calls[0][2]["json"]["instructions"]
                self.assertIn("explicitly state the conflict in content", instructions)
                self.assertIn("preserve the alternatives and their stated contexts", instructions)
                self.assertIn("Listing the values alone is insufficient", instructions)
                self.assertIn("A shared version alone does not mean the full conditions match", instructions)
                self.assertIn("both claims apply to the same situation under the same full conditions", instructions)
                self.assertIn("the condition that triggers the exception", instructions)
                self.assertIn("Preserve explicit priority rules", instructions)
                self.assertIn("両者は矛盾しています。", instructions)
                self.assertIn("適用条件が異なるため、両方の値がそれぞれの条件で有効です。", instructions)
                self.assertEqual(transport.calls[0][2]["json"]["input"], "Synthetic input")

    async def test_rejects_incomplete_refused_duplicate_and_oversize_output(self):
        for body in (_body("{}", status="incomplete"), _body("{}", part="refusal"),
                     _body('{"content":"a","content":"b"}'), b" " * (128 * 1024 + 1)):
            with self.subTest(length=len(body)):
                transport = _Transport(body)
                with self.assertRaises(ValueError):
                    await self.request(transport)
                self.assertEqual(len(transport.calls), 1)
                self.assertEqual(transport.released, ["response", "client"])

    async def test_cancellation_closes_the_response_and_client(self):
        transport = _Transport(None)
        request = asyncio.create_task(self.request(transport))
        await asyncio.wait_for(transport.reading.wait(), 1)
        request.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await request
        self.assertEqual(transport.released, ["response", "client"])

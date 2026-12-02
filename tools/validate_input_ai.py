"""Exercise the installed Responses API transport using an HTTP fixture."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import json

import httpx

from nymph_toolkit.adapters.input_candidate._responses import prepare_with_responses


_FIRST = "The handbook sets burst to 3 items."
_SECOND = "The example sets burst to 5 items."
_DOCUMENT = f"Both sources refer to v2.6. {_FIRST} {_SECOND}"
_RESULT = {
    "content": "", "kind": None, "source_kind": None, "notes": [],
    "settings": [{"name": "burst", "version": "v2.6", "conditions": [], "priority": None, "values": [
        {"value": "3", "unit": "items", "value_kind": "number", "source": "handbook", "quote": _FIRST},
        {"value": "5", "unit": "items", "value_kind": "number", "source": "example", "quote": _SECOND},
    ]}],
}


async def verify_responses():
    def reply(message):
        assert message.url == "https://api.openai.com/v1/responses"
        assert message.method == "POST"
        assert message.headers["Authorization"] == "Bearer fixture-key"
        request = json.loads(message.content)
        assert request["store"] is False and request["stream"] is False and not request["tools"]
        assert request["input"] == _DOCUMENT
        body = {"status": "completed", "output": [{"type": "message", "status": "completed",
                 "role": "assistant", "content": [{"type": "output_text", "text": json.dumps(_RESULT)}]}]}
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(body).encode("utf-8")))

    def client_factory(**settings):
        return httpx.AsyncClient(transport=httpx.MockTransport(reply), **settings)

    candidate = await prepare_with_responses(key="fixture-key", model_id="fixture", operation="summarize",
                                             content=_DOCUMENT, client_factory=client_factory)
    assert candidate == {"content": "v2.6. burst (handbook) is 3 items.\nv2.6. burst (example) is 5 items.\n"
                                    "The values for burst conflict under the same conditions and cannot be resolved.",
                         "kind": None, "source_kind": None}
    print("Responses API HTTP client and structured result: PASS")


async def main():
    async with asyncio.timeout(20):
        await verify_responses()


if __name__ == "__main__":
    asyncio.run(main())

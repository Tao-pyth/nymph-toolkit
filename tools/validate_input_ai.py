"""Exercise the installed Responses API transport using an HTTP fixture."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import json

import httpx

from nymph_toolkit.adapters.input_candidate._responses import prepare_with_responses


_CANDIDATE = {"content": "synthetic summary", "kind": None, "source_kind": None}


async def verify_responses():
    def reply(message):
        assert message.url == "https://api.openai.com/v1/responses"
        assert message.method == "POST"
        assert message.headers["Authorization"] == "Bearer fixture-key"
        request = json.loads(message.content)
        assert request["store"] is False and request["stream"] is False and not request["tools"]
        assert request["input"] == "synthetic document"
        body = {"status": "completed", "output": [{"type": "message", "status": "completed",
                 "role": "assistant", "content": [{"type": "output_text", "text": json.dumps(_CANDIDATE)}]}]}
        return httpx.Response(200, stream=httpx.ByteStream(json.dumps(body).encode("utf-8")))

    def client_factory(**settings):
        return httpx.AsyncClient(transport=httpx.MockTransport(reply), **settings)

    candidate = await prepare_with_responses(key="fixture-key", model_id="fixture", operation="summarize",
                                             content="synthetic document", client_factory=client_factory)
    assert candidate == _CANDIDATE
    print("Responses API HTTP client and structured result: PASS")


async def main():
    async with asyncio.timeout(20):
        await verify_responses()


if __name__ == "__main__":
    asyncio.run(main())

"""Exercise installed AI transports using only a local CLI and HTTP fixture."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import httpx

from nymph_toolkit.adapters.input_candidate._codex import prepare_with_codex
from nymph_toolkit.adapters.input_candidate._responses import prepare_with_responses


_CANDIDATE = {"content": "synthetic summary", "kind": None, "source_kind": None}
_CLI = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    int ephemeral = 0;
    int schema = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--ephemeral")) ephemeral = 1;
        if (!strcmp(argv[i], "--output-schema") && i + 1 < argc
                && !access(argv[i + 1], R_OK)) schema = 1;
    }
    if (!ephemeral || !schema || getenv("NTK_OUTSIDE_ENV") || !getenv("CODEX_API_KEY")) return 2;
    char line[80];
    if (!fgets(line, sizeof line, stdin) || strcmp(line, "synthetic document")) return 3;
    puts("{\"type\":\"thread.started\"}");
    puts("{\"type\":\"turn.started\"}");
    puts("{\"type\":\"item.completed\",\"item\":{\"type\":\"agent_message\",\"text\":\""
         "{\\\"content\\\":\\\"synthetic summary\\\",\\\"kind\\\":null,\\\"source_kind\\\":null}\"}}");
    puts("{\"type\":\"turn.completed\"}");
    return 0;
}
"""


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


async def verify_codex():
    with TemporaryDirectory(prefix="ntk-transport-fixture-") as directory:
        root = Path(directory)
        source = root / "fixture.c"
        binary = root / "fixture"
        source.write_text(_CLI, encoding="utf-8")
        subprocess.run(["cc", str(source), "-o", str(binary)], check=True)
        os.environ["NTK_OUTSIDE_ENV"] = "not in the child"
        candidate = await prepare_with_codex(binary=binary, key="fixture-key", model_id="fixture",
                                             operation="summarize", content="synthetic document")
    assert candidate == _CANDIDATE
    print("Codex Linux namespace, local CLI and structured result: PASS")


async def main():
    async with asyncio.timeout(20):
        await verify_responses()
        await verify_codex()


if __name__ == "__main__":
    asyncio.run(main())

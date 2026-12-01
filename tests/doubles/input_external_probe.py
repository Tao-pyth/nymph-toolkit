"""Offline external-candidate fixtures for real Core routing tests."""

# SPDX-License-Identifier: Apache-2.0
from unittest.mock import patch

from examples.input_candidate_demo import _LABELS, Requester, request
from nymph_toolkit.adapters import input_candidate
from nymph_toolkit.contracts import OperationFailure
from nymph_toolkit.contracts.input_candidate import INPUT_CANDIDATE_KEY
from nymph_toolkit.contracts.memory import MEMORY_KEY


class OfflinePreparation(input_candidate._Preparation):
    async def _call_external(self, content):
        async def simulate(**values):
            assert values["key"] == "fixture-key"
            assert values["model_id"] == "fixture"
            assert set(values) == {"content", "operation", "model_id", "key"} | (
                {"binary"} if self.provider == "codex" else set())
            return {"content": f"抽出: {values['content']}", "kind": "knowledge", "source_kind": None}

        selected = "prepare_with_codex" if self.provider == "codex" else "prepare_with_responses"
        with patch.object(input_candidate, selected, simulate), patch.object(
                input_candidate, "lookup_secret", return_value="fixture-key"):
            return await super()._call_external(content)


class ExternalRequester(Requester):
    async def exercise(self, provider):
        await self.core.bind(INPUT_CANDIDATE_KEY, "candidate", timeout=5)
        await self.core.bind(MEMORY_KEY, "memory", timeout=5)
        direct = await self.core.prepare(INPUT_CANDIDATE_KEY, timeout=5)
        try:
            for index, kind in enumerate(_LABELS):
                supplied = request(kind)
                denied = await direct.acall("prepare", supplied, timeout=5)
                assert denied["code"] == "send_not_permitted", denied
                supplied["permission"] = {"destination": provider, "fields": ["content"]}
                prepared = await direct.acall("prepare", supplied, timeout=5)
                assert prepared == await self.core.invoke(INPUT_CANDIDATE_KEY, "prepare", supplied, timeout=5)
                assert prepared["status"] == "ready", prepared
                record = prepared["record"]
                assert record == {
                    **supplied["fields"], "record_id": supplied["record_id"], "source": supplied["input"]["source"],
                    "content": f"抽出: {supplied['input']['content']}",
                }
                originals = await self.core.invoke(MEMORY_KEY, "query", timeout=5)
                assert len(originals["records"]) == index
                saved = await self.core.invoke(MEMORY_KEY, "put", record, timeout=5)
                assert isinstance(saved, dict), saved
                assert await self.core.invoke(MEMORY_KEY, "get", record["record_id"], timeout=5) == saved
                conflicting = await self.core.invoke(MEMORY_KEY, "put", {**record, "content": "other"}, timeout=5)
                assert isinstance(conflicting, OperationFailure) and conflicting.code == "memory.conflict"
            return {"provider": provider, "saved": len(_LABELS)}
        finally:
            await direct.close()


def candidate_factory(context, config):
    return OfflinePreparation(context, config)


def requester_factory(context, config):
    return ExternalRequester(context)

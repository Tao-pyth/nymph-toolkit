"""Stage input candidates and apply an explicit Memory adoption once."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, RuntimeService, TemporaryUnavailable
from nymph_toolkit.contracts._memory_record import FIELDS, canonical, identifier, timestamp
from nymph_toolkit.contracts.input_candidate import INPUT_CANDIDATE_CONTRACT, INPUT_LEDGER_CONTRACT
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT
from nymph_toolkit.adapter_support import InputAdapter, provider_id, settled, snapshot
from ._ledger_store import LedgerStore, encode

MAX_REQUEST_BYTES = 32768
_METHODS = ("defaults", "mock_ai", "ai")
_PROVENANCE = ("explicit", "input", "default", "ai")
_METADATA = {"method_id", "configuration_version"}
_REQUIRED_READY = _METADATA | {"status", "record", "provenance", "acquisition"}


def _utc(value):
    return value.isoformat(timespec="microseconds")


def _now():
    return datetime.now(timezone.utc)


def _sha(data):
    return sha256(data.encode("utf-8")).hexdigest()


def _candidate_id(candidate_id):
    identifier(candidate_id)
    if "\x00" in candidate_id:
        raise ValueError("candidate_id cannot contain NUL")


def _payload(prepared, request, request_hash, created, duration, retain_original):
    if type(prepared) is not dict or not _REQUIRED_READY <= prepared.keys() or (
        prepared.keys() - (_REQUIRED_READY | {"model_id"})
    ):
        raise ValueError("Unexpected preparation receipt")
    method, version = prepared["method_id"], prepared["configuration_version"]
    model = prepared.get("model_id")
    if (method not in _METHODS or type(version) is not int or not 1 <= version <= 2**63 - 1
            or (method == "defaults" and model is not None)
            or (method != "defaults" and (type(model) is not str or not model.strip()
                                          or len(model.encode("utf-8")) > 256))):
        raise ValueError("Invalid preparation version or model")
    record, normalized = canonical(prepared["record"])
    acquired, provenance = request["input"], prepared["provenance"]
    if (type(acquired) is not dict or type(acquired.get("content")) is not str or not acquired["content"].strip()
            or type(acquired.get("acquisition")) is not str or not acquired["acquisition"].strip()
            or record["record_id"] != request["record_id"] or record["source"] != acquired["source"]
            or prepared["acquisition"] != acquired["acquisition"]
            or acquired["input_type"] not in ("document", "conversation", "web")
            or type(provenance) is not dict or set(provenance) != FIELDS
            or any(value not in _PROVENANCE for value in provenance.values())):
        raise ValueError("Preparation receipt does not match the supplied input")
    payload = {
        "request_sha256": request_hash, "original_sha256": _sha(acquired["content"]),
        "record_sha256": _sha(normalized), "record_id": record["record_id"],
        "input_type": acquired["input_type"], "source": acquired["source"], "acquisition": acquired["acquisition"],
        "method_id": method, "configuration_version": version, "model_id": model, "provenance": provenance,
        "created_at": _utc(created), "expires_at": _utc(created + timedelta(seconds=duration)), "record": record,
    }
    if retain_original:
        payload["original"] = acquired["content"]
    return payload


def _memory_receipt(result, expected):
    if (set(result) != FIELDS | {"sequence", "stored_at"} or type(result["sequence"]) is not int
            or not 1 <= result["sequence"] <= 2**63 - 1):
        raise ValueError("Unexpected Memory receipt")
    actual, _ = canonical({key: result[key] for key in FIELDS})
    if actual != expected:
        return None
    return {
        "record_id": expected["record_id"], "sequence": result["sequence"],
        "stored_at": timestamp(result["stored_at"]),
    }


class _Ledger(InputAdapter):
    def __init__(self, context, config):
        required = {"path", "preparation_module_id", "memory_module_id", "ttl_seconds"}
        if type(config) is not dict or not required <= config.keys() or config.keys() - (required | {"retain_original"}):
            raise ValueError("Candidate ledger requires a path, preparation provider, Memory provider and TTL")
        self.ttl = config["ttl_seconds"]
        self.retain_original = config.get("retain_original", False)
        if type(self.ttl) is not int or not 1 <= self.ttl <= 86400 or type(self.retain_original) is not bool:
            raise ValueError("ttl_seconds requires 1..86400 and retain_original requires a boolean")
        self.store = LedgerStore(config["path"])
        providers = {
            INPUT_CANDIDATE_CONTRACT.key: provider_id(config["preparation_module_id"]),
            MEMORY_CONTRACT.key: provider_id(config["memory_module_id"]),
        }
        super().__init__(context, INPUT_LEDGER_CONTRACT, {
            "stage": self.stage, "get_candidate": self.get_candidate, "adopt": self.adopt,
        }, providers, worker=True)

    async def start(self):
        await settled(asyncio.create_task(asyncio.to_thread(self.store.initialize)))
        await super().start()

    async def stage(self, candidate_id, request):
        try:
            _candidate_id(candidate_id)
            request = snapshot(request)
            if type(request) is not dict:
                raise ValueError("The prepare request must be an object")
            encoded = encode(request)
            if len(encoded) > MAX_REQUEST_BYTES:
                raise ValueError("The prepare request exceeds the candidate ledger limit")
        except (ValueError, TypeError, RecursionError) as error:
            return OperationFailure("candidate.invalid", str(error))
        return await self.submit(self._stage, candidate_id, request, _sha(encoded))

    async def get_candidate(self, candidate_id):
        try:
            _candidate_id(candidate_id)
        except ValueError as error:
            return OperationFailure("candidate.invalid", str(error))
        return await self.submit(self._get_candidate, candidate_id)

    async def adopt(self, candidate_id):
        try:
            _candidate_id(candidate_id)
        except ValueError as error:
            return OperationFailure("candidate.invalid", str(error))
        return await self.submit(self._adopt, candidate_id)

    async def _stage(self, candidate_id, request, request_hash):
        prior = await self.work(self.store.apply, "admit", candidate_id, request_hash, _utc(_now()))
        if prior is not None:
            return prior
        prepared = await self.forward(INPUT_CANDIDATE_CONTRACT, "prepare", [request], {}, timeout=65)
        if type(prepared) is not dict or prepared.get("status") != "ready":
            return prepared
        created = _now()
        try:
            payload = _payload(prepared, request, request_hash, created, self.ttl, self.retain_original)
        except (ValueError, TypeError, KeyError, OverflowError):
            return OperationFailure("candidate.preparation", "Could not validate the preparation receipt")
        return await self.work(self.store.apply, "stage", candidate_id, payload, _utc(created))

    async def _get_candidate(self, candidate_id):
        row = await self.work(self.store.apply, "get", candidate_id, _utc(_now()))
        if type(row) is dict and row["status"] == "adopting":
            return await self._resolve_adoption(candidate_id, row, save=False)
        return row

    async def _adopt(self, candidate_id):
        started = await self.work(self.store.apply, "begin", candidate_id, _utc(_now()))
        if isinstance(started, OperationFailure):
            return started
        row, save = started
        if row["status"] == "expired":
            return OperationFailure("candidate.expired", "The candidate can no longer be adopted")
        if row["status"] == "adopted":
            return row
        return await self._resolve_adoption(candidate_id, row, save=save)

    async def _resolve_adoption(self, candidate_id, row, *, save):
        expected = row["record"]
        if save:
            result = await self.forward(MEMORY_CONTRACT, "put", [expected], {})
            if isinstance(result, (OperationFailure, TemporaryUnavailable)):
                reset = await self.work(self.store.apply, "complete", candidate_id, _utc(_now()), None)
                return reset if isinstance(reset, OperationFailure) else result
        else:
            result = await self.forward(MEMORY_CONTRACT, "get", [expected["record_id"]], {})
            if isinstance(result, OperationFailure) and result.code == "memory.not_found":
                return row
        if type(result) is not dict:
            return result
        try:
            receipt = _memory_receipt(result, expected)
        except (ValueError, TypeError, OverflowError):
            return OperationFailure("candidate.memory", "Could not validate the Memory receipt")
        if receipt is None:
            return OperationFailure("candidate.conflict", "The Memory ID has different content")
        return await self.work(self.store.apply, "complete", candidate_id, _utc(_now()), receipt)


def ledger_factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    return _Ledger(context, config)

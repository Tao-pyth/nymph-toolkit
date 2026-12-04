"""Prepare explicit Memory candidates using a configured preparation method."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import math

from nymph_toolkit.contracts import ModuleContextProtocol, RuntimeService
from nymph_toolkit.adapter_support import (
    InputAdapter, MemoryRecordTooLarge, canonical_memory_record, default_credentials_file,
    lookup_credential_reference, memory_record_identifier, memory_record_labels, memory_record_timestamp,
    snapshot,
)
from nymph_toolkit.contracts.input_candidate import INPUT_CANDIDATE_CONTRACT

from ._responses import prepare_with_responses

__all__ = ["factory"]

_INPUT_FIELDS = ("input_type", "content", "source", "acquisition")
_LABELS = memory_record_labels()
_INPUT_TYPES = ("web", "document", "conversation")
_PROVIDER = "responses"
_MAX_EXTERNAL_BYTES = 64 * 1024


def _text(value):
    if type(value) is not str or not value.strip():
        raise ValueError("Expected nonempty text")
    value.encode("utf-8")


def _labels(value):
    if type(value) is not dict or value.keys() - _LABELS.keys():
        raise ValueError("Unknown record label")
    for name, label in value.items():
        if label not in _LABELS[name]:
            raise ValueError("Invalid record label")


class _LocalMockAPI:
    def __init__(self, response):
        self._response = response

    async def __call__(self, *, content, operation):
        # This fixture has no transport, credentials or external destination.
        return snapshot(self._response)


def _external_settings(config):
    required = {"method", "configuration_version", "enable_ai", "model_id", "operation"}
    if not required <= config.keys() or config.keys() - (required | {"timeout", "api_key_ref"}):
        raise ValueError("Invalid AI preparation settings")
    _text(config["model_id"])
    if config["operation"] not in ("summarize", "extract"):
        raise ValueError("Unknown AI preparation operation")
    timeout = config.get("timeout", 30)
    if type(timeout) not in (int, float) or not 0 < timeout <= 60 or not math.isfinite(timeout):
        raise ValueError("timeout must be in (0, 60] seconds")
    if "api_key_ref" not in config:
        raise ValueError("AI preparation requires a credential reference")
    from nymph_toolkit.adapter_support import credential_reference_name

    credential_reference_name(config["api_key_ref"])
    return timeout


class _Preparation(InputAdapter):
    def __init__(self, context, config, *, mock_api=None):
        config = snapshot(config)
        if type(config) is not dict:
            raise ValueError("Input preparation settings must be an object")
        self.method = config.get("method")
        version = config.get("configuration_version")
        if type(version) is not int or version < 1:
            raise ValueError("configuration_version must be a positive integer")
        enable_ai = config.get("enable_ai")
        if type(enable_ai) is not bool or enable_ai != (self.method == "ai"):
            raise ValueError("enable_ai must match the selected preparation method")
        self.metadata = {"method_id": self.method, "configuration_version": version}
        shared = {"method", "configuration_version", "enable_ai"}
        if self.method == "defaults":
            if set(config) != shared | {"defaults"}:
                raise ValueError("defaults requires per-input-type labels")
            self.defaults = config["defaults"]
            if type(self.defaults) is not dict or self.defaults.keys() - set(_INPUT_TYPES):
                raise ValueError("Unknown input type in defaults")
            for labels in self.defaults.values():
                _labels(labels)
        elif self.method == "mock_ai":
            if set(config) != shared | {"model_id", "operation", "timeout", "response"}:
                raise ValueError("mock_ai requires model_id, operation, timeout and response")
            _text(config["model_id"])
            if config["operation"] not in ("summarize", "extract"):
                raise ValueError("Unknown mock AI operation")
            timeout = config["timeout"]
            if type(timeout) not in (int, float) or not 0 < timeout <= 60 or not math.isfinite(timeout):
                raise ValueError("timeout must be in (0, 60] seconds")
            self.metadata["model_id"] = config["model_id"]
            self.operation, self.timeout = config["operation"], timeout
            self.mock_api = _LocalMockAPI(config["response"]) if mock_api is None else mock_api
        elif self.method == "ai":
            self.timeout = _external_settings(config)
            self.operation = config["operation"]
            self.metadata["model_id"] = config["model_id"]
            self.api_key_ref = config.get("api_key_ref")
            self.credentials_path = default_credentials_file()
        else:
            raise ValueError("method must be defaults, mock_ai or ai")
        super().__init__(context, INPUT_CANDIDATE_CONTRACT, {"prepare": self.prepare}, {})

    def _failed(self, stage, code):
        return dict(self.metadata, status="failed", stage=stage, code=code)

    def _needs_input(self, missing, reason, **details):
        return dict(self.metadata, status="needs_input", missing=missing, reason=reason, **details)

    async def prepare(self, request):
        try:
            request = snapshot(request)
            if type(request) is not dict or request.keys() - {"record_id", "input", "fields", "permission"}:
                raise ValueError("Invalid request")
            acquired = request.get("input", {})
            fields = request.get("fields", {})
            if type(acquired) is not dict or acquired.keys() - set(_INPUT_FIELDS):
                raise ValueError("Invalid acquired input")
            if type(fields) is not dict or fields.keys() - {"kind", "source_kind", "occurred_at"}:
                raise ValueError("Invalid explicit fields")
            if "record_id" in request:
                memory_record_identifier(request["record_id"])
            for name, value in acquired.items():
                _text(value)
                if name == "input_type" and value not in _INPUT_TYPES:
                    raise ValueError("Unknown input type")
            _labels({key: value for key, value in fields.items() if key in _LABELS})
            if "occurred_at" in fields:
                _text(fields["occurred_at"])
                memory_record_timestamp(fields["occurred_at"])
        except (ValueError, TypeError, OverflowError, RecursionError):
            return self._failed("request", "invalid_input")
        missing = [key for key in ("record_id",) if key not in request]
        missing.extend("input." + key for key in _INPUT_FIELDS if key not in acquired)
        if "occurred_at" not in fields:
            missing.append("occurred_at")
        if missing:
            return self._needs_input(missing, "required_fields")
        return await self.submit(self._prepare, request, acquired, fields, cancel_operation=self.method == "ai")

    async def _call_external(self, content):
        if self.api_key_ref is None:
            raise ValueError("Credential reference is not configured")
        key = lookup_credential_reference(self.api_key_ref, self.credentials_path)
        if key is None:
            raise ValueError("Credential missing or invalid")
        return await prepare_with_responses(content=content, operation=self.operation,
                                            model_id=self.metadata["model_id"], key=key)

    async def _close(self):
        if self.method == "ai" and self.active is not None and not self.active.done() and not self.active.cancelling():
            self.active.cancel()
        await super()._close()

    async def _prepare(self, request, acquired, explicit):
        record = {"record_id": request["record_id"], "source": acquired["source"],
                  "content": acquired["content"], **explicit}
        provenance = {"record_id": "explicit", "source": "input", "content": "input"}
        provenance.update(dict.fromkeys(explicit, "explicit"))
        if self.method == "defaults":
            for key, value in self.defaults.get(acquired["input_type"], {}).items():
                if key not in record:
                    record[key] = value
                    provenance[key] = "default"
        else:
            external = self.method == "ai"
            permission = {"destination": _PROVIDER if external else "mock", "fields": ["content"]}
            if request.get("permission") != permission:
                return self._failed("permission", "send_not_permitted")
            content = acquired["content"]
            if external and len(content.encode("utf-8")) > _MAX_EXTERNAL_BYTES:
                return self._failed("validation", "too_large")
            try:
                async with asyncio.timeout(self.timeout):
                    if external:
                        response = snapshot(await self._call_external(content))
                    else:
                        response = snapshot(await self.mock_api(content=content, operation=self.operation))
                keys = {"content", *_LABELS}
                if type(response) is not dict or response.keys() - keys or external and response.keys() != keys:
                    raise ValueError("Invalid AI response")
                _text(response.get("content"))
                labels = {name: response[name] for name in _LABELS if name in response
                          and (not external or response[name] is not None)}
                _labels(labels)
            except Exception:
                return self._failed("preparation", "external_processing_failed")
            missing = [name for name in _LABELS if name not in record]
            if missing:
                proposals = {name: labels[name] for name in missing if name in labels}
                return self._needs_input(missing, "explicit_labels_required", proposals=proposals)
            record["content"] = response["content"]
            provenance["content"] = "ai"
        missing = [name for name in _LABELS if name not in record]
        if missing:
            return self._needs_input(missing, "required_fields")
        try:
            canonical_memory_record(record)
        except MemoryRecordTooLarge:
            return self._failed("validation", "too_large")
        except (ValueError, OverflowError):
            return self._failed("validation", "invalid_input")
        return dict(self.metadata, status="ready", record=record,
                    provenance=provenance, acquisition=acquired["acquisition"])


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    return _Preparation(context, config)

"""Prepare explicit Memory candidates using a configured preparation method."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
import math
from pathlib import Path

from nymph_toolkit.contracts import ModuleContextProtocol, RuntimeService
from nymph_toolkit.contracts._memory_record import KINDS, SOURCES, RecordTooLarge, canonical, identifier, timestamp
from nymph_toolkit.contracts.diagnostics import CredentialField
from nymph_toolkit.contracts.input_candidate import INPUT_CANDIDATE_CONTRACT

from .._credentials import default_file, lookup_secret
from .._interaction import InputAdapter, snapshot
from ._codex import prepare_with_codex
from ._responses import prepare_with_responses

__all__ = ["factory"]

_INPUT_FIELDS = ("input_type", "content", "source", "acquisition")
_LABELS = {"kind": KINDS, "source_kind": SOURCES}
_INPUT_TYPES = ("web", "document", "conversation")
_PROVIDERS = {"codex": ("CODEX_API_KEY", "Codex APIキー"),
              "responses": ("OPENAI_API_KEY", "OpenAI APIキー")}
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
    provider = config.get("provider")
    if type(provider) is not str or provider not in _PROVIDERS:
        raise ValueError("Unknown AI preparation provider")
    required = {"method", "configuration_version", "provider", "model_id", "operation"}
    if provider == "codex":
        required.add("codex_path")
    if not required <= config.keys() or config.keys() - (required | {"timeout"}):
        raise ValueError("Invalid AI preparation settings")
    _text(config["model_id"])
    if config["operation"] not in ("summarize", "extract"):
        raise ValueError("Unknown AI preparation operation")
    timeout = config.get("timeout", 30)
    if type(timeout) not in (int, float) or not 0 < timeout <= 60 or not math.isfinite(timeout):
        raise ValueError("timeout must be in (0, 60] seconds")
    binary = None
    if provider == "codex":
        _text(config["codex_path"])
        binary = Path(config["codex_path"])
        if not binary.is_absolute() or not binary.name or "\x00" in str(binary):
            raise ValueError("codex_path must be the absolute path to the executable")
    return provider, timeout, binary


class _Preparation(InputAdapter):
    def __init__(self, context, config, *, mock_api=None):
        config = snapshot(config)
        if type(config) is not dict:
            raise ValueError("Input preparation settings must be an object")
        self.method = config.get("method")
        version = config.get("configuration_version")
        if type(version) is not int or version < 1:
            raise ValueError("configuration_version must be a positive integer")
        self.metadata = {"method_id": self.method, "configuration_version": version}
        shared = {"method", "configuration_version"}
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
            self.provider, self.timeout, self.codex_path = _external_settings(config)
            self.operation = config["operation"]
            self.metadata["model_id"] = config["model_id"]
            self.credentials_path = default_file()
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
                identifier(request["record_id"])
            for name, value in acquired.items():
                _text(value)
                if name == "input_type" and value not in _INPUT_TYPES:
                    raise ValueError("Unknown input type")
            _labels({key: value for key, value in fields.items() if key in _LABELS})
            if "occurred_at" in fields:
                _text(fields["occurred_at"])
                timestamp(fields["occurred_at"])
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
        key = lookup_secret(self.credentials_path, _PROVIDERS[self.provider][0])
        if key is None:
            raise ValueError("Credential missing or invalid")
        options = {"content": content, "operation": self.operation, "model_id": self.metadata["model_id"], "key": key}
        if self.provider == "codex":
            return await prepare_with_codex(binary=self.codex_path, **options)
        return await prepare_with_responses(**options)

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
            permission = {"destination": self.provider if external else "mock", "fields": ["content"]}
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
            canonical(record)
        except RecordTooLarge:
            return self._failed("validation", "too_large")
        except (ValueError, OverflowError):
            return self._failed("validation", "invalid_input")
        return dict(self.metadata, status="ready", record=record,
                    provenance=provenance, acquisition=acquired["acquisition"])


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    return _Preparation(context, config)


def _management_fields(config):
    if type(config) is not dict or config.get("method") != "ai":
        return ()
    provider, _, _ = _external_settings(config)
    key, label = _PROVIDERS[provider]
    return (CredentialField("api-key", label, default_file(), key),)


factory.management_fields = _management_fields

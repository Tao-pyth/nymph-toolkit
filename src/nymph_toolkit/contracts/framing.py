"""Size application replies using the same value encoding as NTK IPC."""

# SPDX-License-Identifier: Apache-2.0
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import datetime, timedelta
from enum import Enum
import json

from nymph_toolkit import contracts
from .activities import _Unchanged
from .hybrid import ProtocolError, RemoteError


__all__ = ["result_frame_budget"]


def _types():
    return {value.__name__: value for name in contracts.__all__
            if isinstance((value := getattr(contracts, name)), type)
            and (is_dataclass(value) or issubclass(value, Enum))} | {"_Unchanged": _Unchanged}


def _encode(value, depth=0):
    if depth > 64:
        raise ProtocolError("Value nesting exceeds 64")
    enc = lambda item: _encode(item, depth + 1)
    if isinstance(value, Enum):
        return {"$enum": type(value).__name__, "value": value.value}
    if value is None or type(value) in (bool, int, float, str):
        return value
    if isinstance(value, datetime):
        return {"$datetime": value.isoformat()}
    if isinstance(value, timedelta):
        return {"$duration_us": (value.days * 86400 + value.seconds) * 1000000 + value.microseconds}
    if isinstance(value, BaseException):
        if isinstance(value, RemoteError):
            return {"$error": [value.module_id, value.remote_type, value.message]}
        return {"$error": ["", type(value).__name__, str(value)]}
    if is_dataclass(value) and type(value).__name__ in _types():
        return {"$type": type(value).__name__, "fields": {f.name: enc(getattr(value, f.name)) for f in fields(value)}}
    if isinstance(value, Mapping):
        return {"$map": [[enc(k), enc(v)] for k, v in value.items()]}
    if isinstance(value, tuple):
        return {"$tuple": [enc(v) for v in value]}
    if isinstance(value, frozenset):
        return {"$set": [enc(v) for v in sorted(value)]}
    if isinstance(value, list):
        return [enc(v) for v in value]
    raise ProtocolError(f"Unsupported wire value: {type(value).__name__}")


def _frame_bytes(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise ProtocolError(str(exc)) from exc


def result_frame_budget(value):
    """Return the byte budget for an encoded reply, including 128 bytes for RPC headers.

    Use the same budget for local and remote callers. The reserved space covers
    the protocol version, 32-character generation, result kind and correlation ID
    independently of the current connection. The transport checks the actual frame.
    Unsupported NTK values and non-finite numbers raise ProtocolError.
    """
    return 128 + len(_frame_bytes(_encode(value)))

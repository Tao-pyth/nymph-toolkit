"""Shaping and identifying the explicit observation payload stored in Memory."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json

OBSERVATION_SCHEMA = "ntk.event.observed/1"
EVENT_FIELDS = ("actor", "target", "action", "negated")


def _bounded_text(value, length):
    return (type(value) is str and bool(value) and value == value.strip()
            and "\x00" not in value and len(value.encode("utf-8")) <= length)


def record_identifier(value):
    if not _bounded_text(value, 128):
        raise ValueError("Record ID must be trimmed nonempty UTF-8 text of at most 128 bytes")
    return value


def event_values(event):
    if type(event) is not dict or set(event) != set(EVENT_FIELDS):
        raise ValueError("Event requires actor, target, action and negated")
    if any(not _bounded_text(event[key], 64) for key in EVENT_FIELDS[:-1]) or type(event["negated"]) is not bool:
        raise ValueError("Event labels must be trimmed text of at most 64 bytes; negated must be a boolean")
    return {key: event[key] for key in EVENT_FIELDS}


def encode_event(event):
    return json.dumps({"schema": OBSERVATION_SCHEMA, "event": event_values(event)},
                      ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def memory_evidence(record):
    encoded = json.dumps(record, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    return {
        "record_id": record["record_id"],
        "source": record["source"],
        "source_kind": record["source_kind"],
        "occurred_at": record["occurred_at"],
        "fingerprint": hashlib.sha256(encoded).hexdigest(),
    }


def decode_observation(record):
    if record["kind"] != "experience" or record["source_kind"] != "observed":
        raise ValueError("Record does not describe an observation")
    value = json.loads(record["content"])
    if type(value) is not dict or set(value) != {"schema", "event"} or value["schema"] != OBSERVATION_SCHEMA:
        raise ValueError("Record does not have the event observation format")
    return dict(memory_evidence(record), event=event_values(value["event"]))

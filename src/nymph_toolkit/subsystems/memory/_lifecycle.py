"""Atomic commands that retire immutable Memory IDs and preserve their receipts."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json

from nymph_toolkit.contracts import OperationFailure
from ._records import canonical, identifier

SCHEMA = """CREATE TABLE record_changes (
    command_id TEXT PRIMARY KEY NOT NULL,
    record_id TEXT UNIQUE NOT NULL REFERENCES records(record_id),
    status TEXT NOT NULL CHECK(status IN ('superseded', 'forgotten')),
    replacement_id TEXT UNIQUE REFERENCES records(record_id),
    request_sha256 TEXT NOT NULL CHECK(length(request_sha256) = 64),
    changed_at TEXT NOT NULL,
    CHECK((status = 'superseded' AND replacement_id IS NOT NULL AND replacement_id <> record_id)
          OR (status = 'forgotten' AND replacement_id IS NULL))
)"""
_COLUMNS = ("command_id", "record_id", "status", "replacement_id", "request_sha256", "changed_at")
ACTIVE = "AND NOT EXISTS (SELECT 1 FROM record_changes WHERE record_changes.record_id = records.record_id)"
_COMMAND_LIMIT = 4096


def _schema_signature(statement):
    return statement.strip().rstrip(";").casefold()


@contextmanager
def transaction(connection):
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


def validate(connection):
    # Format 2 is application-owned; keep SQLite's declared constraints intact.
    definition = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'record_changes'"
    ).fetchone()
    if definition is None or _schema_signature(definition[0]) != _schema_signature(SCHEMA):
        raise ValueError("Invalid Memory lifecycle schema")
    fields = connection.execute("PRAGMA table_info(record_changes)").fetchall()
    if [(row[1], row[2]) for row in fields] != [(name, "TEXT") for name in _COLUMNS]:
        raise ValueError("Invalid Memory lifecycle schema")
    if connection.execute("PRAGMA foreign_key_check(record_changes)").fetchall():
        raise ValueError("Memory lifecycle history has missing records")


class Lifecycle:
    def __init__(self, connection):
        self.connection = connection

    def inactive(self, record_id):
        return self.connection.execute("SELECT 1 FROM record_changes WHERE record_id = ?", (record_id,)).fetchone() is not None

    @staticmethod
    def _receipt(row):
        return dict(zip(_COLUMNS, row, strict=True))

    @staticmethod
    def _reported(row):
        receipt = Lifecycle._receipt(row)
        del receipt["request_sha256"]
        return receipt

    def _command(self, command_id):
        identifier(command_id)
        return self.connection.execute("SELECT * FROM record_changes WHERE command_id = ?", (command_id,)).fetchone()

    def get_change(self, command_id):
        row = self._command(command_id)
        return self._reported(row) if row is not None else OperationFailure("memory.not_found", "Unknown command_id")

    def supersede(self, command_id, record_id, replacement, insert):
        value, payload = canonical(replacement)
        if value["record_id"] == record_id:
            raise ValueError("The replacement requires a new record_id")
        return self._change(command_id, record_id, "superseded", payload, (insert, value))

    def forget(self, command_id, record_id):
        return self._change(command_id, record_id, "forgotten", None, None)

    def _change(self, command_id, record_id, status, payload, replacement):
        identifier(record_id)
        request = json.dumps((status, record_id, payload), ensure_ascii=True, separators=(",", ":"))
        digest = sha256(request.encode("ascii")).hexdigest()
        with transaction(self.connection):
            existing = self._command(command_id)
            if existing is not None:
                if self._receipt(existing)["request_sha256"] == digest:
                    return self._reported(existing)
                return OperationFailure("memory.command_conflict", "command_id already contains a different change")
            if self.inactive(record_id):
                return OperationFailure("memory.inactive", "The requested record is no longer active")
            if not self._exists(record_id):
                return OperationFailure("memory.not_found", "Unknown record_id")
            if self.connection.execute("SELECT count(*) FROM record_changes").fetchone()[0] >= _COMMAND_LIMIT:
                return OperationFailure("memory.history_full", "Memory lifecycle history is full")
            replacement_id = None
            if replacement is not None:
                insert, value = replacement
                replacement_id = value["record_id"]
                if self._exists(replacement_id):
                    return OperationFailure("memory.conflict", "The replacement record_id already exists")
                insert(value, payload)
            at = datetime.now(timezone.utc).isoformat()
            row = (command_id, record_id, status, replacement_id, digest, at)
            self.connection.execute("INSERT INTO record_changes VALUES(?,?,?,?,?,?)", row)
            return self._reported(row)

    def _exists(self, record_id):
        return self.connection.execute("SELECT 1 FROM records WHERE record_id = ?", (record_id,)).fetchone() is not None

    def references(self, record_ids):
        if type(record_ids) is not tuple or not 1 <= len(record_ids) <= 256:
            raise ValueError("references requires one to 256 record IDs")
        for record_id in record_ids:
            identifier(record_id)
        if len(set(record_ids)) != len(record_ids):
            raise ValueError("references requires distinct record IDs")
        placeholders = ",".join("?" for _ in record_ids)
        rows = self.connection.execute(f"""SELECT records.record_id, record_changes.status,
            record_changes.replacement_id, record_changes.command_id
            FROM records LEFT JOIN record_changes ON record_changes.record_id = records.record_id
            WHERE records.record_id IN ({placeholders})""", record_ids)
        evidence = {row[0]: row[1:] for row in rows}
        values = []
        for record_id in record_ids:
            status, replacement, command = evidence.get(record_id, ("missing", None, None))
            values.append({"record_id": record_id, "state": status or "active",
                           "replacement_id": replacement, "command_id": command})
        return {"references": values}

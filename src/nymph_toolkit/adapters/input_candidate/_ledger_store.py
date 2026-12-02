"""Persist bounded candidate provenance and explicit adoption state."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3

from nymph_toolkit.contracts import OperationFailure

APPLICATION_ID = 0x4E544B49
MAX_CANDIDATES = 4096
_FIELDS = {
    "request_sha256", "original_sha256", "record_sha256", "record_id", "input_type",
    "source", "acquisition", "method_id", "configuration_version", "model_id", "provenance",
    "created_at", "expires_at",
}
_STATE_FIELDS = {
    "staged": {"record"}, "adopting": {"record"}, "adopted": {"memory"}, "expired": set(),
}


def encode(payload):
    return json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


class LedgerStore:
    def __init__(self, path):
        if type(path) is not str or not path or not Path(path).is_absolute():
            raise ValueError("Candidate ledger path must be an absolute file path")
        self.path = path

    @contextmanager
    def _transaction(self):
        # A completed write is visible to a new reader or another process.
        with closing(sqlite3.connect(self.path, timeout=1, isolation_level=None)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            with connection:
                yield connection

    def initialize(self):
        with self._transaction() as connection:
            identity = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            if identity == 0 and version == 0 and not tables:
                connection.execute("""
                    CREATE TABLE candidates (
                        candidate_id TEXT PRIMARY KEY NOT NULL,
                        status TEXT NOT NULL CHECK(status IN ('staged', 'adopting', 'adopted', 'expired')),
                        payload TEXT NOT NULL
                    )
                """)
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute("PRAGMA user_version=1")
                return
            columns = connection.execute("PRAGMA table_info(candidates)").fetchall()
            if (identity != APPLICATION_ID or version != 1 or tables != [("candidates",)]
                    or [(row[1], row[2], row[3], row[5]) for row in columns] != [
                        ("candidate_id", "TEXT", 1, 1), ("status", "TEXT", 1, 0), ("payload", "TEXT", 1, 0),
                    ]
                    or connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]):
                raise sqlite3.DatabaseError("Unsupported or corrupt candidate ledger")

    def apply(self, operation, *args):
        try:
            with self._transaction() as connection:
                return getattr(self, "_" + operation)(connection, *args)
        except sqlite3.Error:
            return OperationFailure("candidate.storage", "Candidate ledger storage failed")

    @staticmethod
    def _read(connection, candidate_id, now):
        row = connection.execute(
            "SELECT status, payload FROM candidates WHERE candidate_id=?", (candidate_id,),
        ).fetchone()
        if row is None:
            return None
        status, value = row
        try:
            payload = json.loads(value)
            required = _FIELDS | _STATE_FIELDS[status]
            allowed = required if status == "expired" else required | {"original"}
            if type(payload) is not dict or not required <= payload.keys() or payload.keys() - allowed:
                raise ValueError("Missing candidate ledger fields")
            if any(type(payload[key]) is not str for key in (
                "created_at", "expires_at", "request_sha256", "original_sha256", "record_sha256", "record_id",
            )):
                raise ValueError("Malformed ledger entry")
        except (ValueError, TypeError, KeyError) as error:
            raise sqlite3.DatabaseError("Invalid candidate ledger payload") from error
        if status == "staged" and now >= payload["expires_at"]:
            status = "expired"
            payload.pop("record", None)
            payload.pop("original", None)
            LedgerStore._save(connection, candidate_id, status, payload)
        return {"candidate_id": candidate_id, "status": status, **payload}

    @staticmethod
    def _save(connection, candidate_id, status, payload):
        connection.execute(
            "UPDATE candidates SET status=?, payload=? WHERE candidate_id=?",
            (status, encode(payload), candidate_id),
        )

    def _get(self, connection, candidate_id, now):
        return self._read(connection, candidate_id, now) or OperationFailure(
            "candidate.not_found", "The candidate is not registered",
        )

    def _admit(self, connection, candidate_id, request_hash, now):
        prior = self._read(connection, candidate_id, now)
        if prior is not None:
            if prior["request_sha256"] != request_hash:
                return OperationFailure("candidate.conflict", "The candidate ID has a different request")
            return prior
        if connection.execute("SELECT count(*) FROM candidates").fetchone()[0] >= MAX_CANDIDATES:
            return OperationFailure("candidate.full", "Candidate ledger storage is full")
        return None

    def _stage(self, connection, candidate_id, payload, now):
        prior = self._admit(connection, candidate_id, payload["request_sha256"], now)
        if prior is not None:
            return prior
        connection.execute(
            "INSERT INTO candidates VALUES (?, 'staged', ?)", (candidate_id, encode(payload)),
        )
        return {"candidate_id": candidate_id, "status": "staged", **payload}

    def _begin(self, connection, candidate_id, now):
        row = self._get(connection, candidate_id, now)
        if isinstance(row, OperationFailure):
            return row
        if row["status"] != "staged":
            return row, False
        payload = {key: value for key, value in row.items() if key not in ("candidate_id", "status")}
        self._save(connection, candidate_id, "adopting", payload)
        return dict(row, status="adopting"), True

    def _complete(self, connection, candidate_id, now, receipt):
        row = self._get(connection, candidate_id, now)
        if isinstance(row, OperationFailure):
            return row
        if row["status"] != "adopting":
            return OperationFailure("candidate.conflict", "The candidate is no longer awaiting adoption")
        payload = {key: value for key, value in row.items() if key not in ("candidate_id", "status")}
        status = "staged"
        if receipt is not None:
            status = "adopted"
            payload.pop("record")
            payload["memory"] = receipt
        self._save(connection, candidate_id, status, payload)
        return self._get(connection, candidate_id, now)

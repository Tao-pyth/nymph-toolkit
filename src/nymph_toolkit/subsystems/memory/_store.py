"""Single-worker SQLite ownership; cancellation never abandons an active write."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from nymph_toolkit.contracts import OperationFailure, TemporaryUnavailable
from . import _lifecycle
from ._records import canonical, filters, identifier
from ._search import match_record

APPLICATION_ID = 0x4E544B4D
_SEARCH_ROW_LIMIT = 4096
SCHEMA = """CREATE TABLE records (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    stored_at TEXT NOT NULL
)"""


async def settled(future):
    """Wait for ownership cleanup even if the awaiting task is repeatedly cancelled."""
    cancelled = False
    while not future.done():
        try:
            await asyncio.shield(future)
        except asyncio.CancelledError:
            cancelled = True
        except Exception:
            break
    if cancelled:
        # Retrieve a worker error as well; cancellation is not proof of rollback.
        if not future.cancelled():
            future.exception()
        raise asyncio.CancelledError
    return future.result()


def _validate_original_keys(connection):
    # Check the constraints on which lifecycle references depend before upgrading
    # legacy records. Inspect their semantics so equivalent index names are valid.
    columns = connection.execute("PRAGMA table_info(records)").fetchall()
    if columns[0][5] != 1 or any(not row[3] or row[5] for row in columns[1:]):
        raise ValueError("Invalid Memory record constraints")
    unique_indexes = connection.execute(
        """SELECT name FROM pragma_index_list('records') WHERE "unique" = 1 AND partial = 0"""
    ).fetchall()
    for (index,) in unique_indexes:
        fields = connection.execute("SELECT name FROM pragma_index_info(?) ORDER BY seqno", (index,)).fetchall()
        if fields == [("record_id",)]:
            return
    raise ValueError("Memory lifecycle requires unique record IDs")


class Store:
    def __init__(self, path, changed=None, *, enable_lifecycle=False):
        if type(path) is not str or not path or not Path(path).is_absolute():
            raise ValueError("Memory path must be an absolute file path")
        self.path, self.changed = path, changed
        self.enable_lifecycle = enable_lifecycle
        self.lifecycle = None
        self.pool = self.connection = None
        self.ready = self.busy = self.closing = False
        self.lock = asyncio.Lock()
        self.stop_task = None

    async def _work(self, function, *args):
        return await settled(asyncio.get_running_loop().run_in_executor(self.pool, function, *args))

    async def start(self):
        if self.pool is not None or self.closing:
            raise RuntimeError("Memory cannot be started twice")
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ntk-memory")
        try:
            async with self.lock:
                await self._work(self._open)
                self.ready = True
        except BaseException:
            await self.stop()
            raise

    def _open(self):
        connection = sqlite3.connect(self.path, timeout=1.0, isolation_level=None)
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            tables = connection.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
            if app_id == 0 and version == 0 and not tables:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(SCHEMA)
                connection.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                connection.execute("PRAGMA user_version = 1")
                connection.commit()
                version = 1
            elif app_id != APPLICATION_ID or version not in (1, 2):
                raise ValueError("Unsupported Memory database identity/version; file left intact")
            expected = [("sequence", "INTEGER"), ("record_id", "TEXT"), ("kind", "TEXT"),
                        ("source_kind", "TEXT"), ("payload", "TEXT"), ("stored_at", "TEXT")]
            actual = [(r[1], r[2]) for r in connection.execute("PRAGMA table_info(records)")]
            if actual != expected or connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("Invalid Memory schema or damaged database")
            if version == 1 and ("record_changes",) in tables:
                raise ValueError("Invalid Memory lifecycle version")
            if version == 1 and self.enable_lifecycle:
                with _lifecycle.transaction(connection):
                    _validate_original_keys(connection)
                    connection.execute(_lifecycle.SCHEMA)
                    # Keep the old database usable if any check on the new table fails.
                    _lifecycle.validate(connection)
                    connection.execute("PRAGMA user_version = 2")
            elif version == 2:
                _lifecycle.validate(connection)
            if version == 2 or self.enable_lifecycle:
                self.lifecycle = _lifecycle.Lifecycle(connection)
        except BaseException:
            connection.close()
            raise
        self.connection = connection

    async def execute(self, operation, *args):
        if not self.ready or self.closing or self.busy:
            return TemporaryUnavailable("Memory is stopped or processing another operation")
        if operation == "put" and type(args[0]) is dict:
            # Accepted fields are strings: a shallow copy snapshots all valid inputs
            # before any await lets the caller mutate its dictionary.
            args = (dict(args[0]),)
        elif operation == "supersede" and type(args[2]) is dict:
            args = (*args[:2], dict(args[2]))
        elif operation == "references" and type(args[0]) is list:
            args = (tuple(args[0]),)
        self.busy = True
        try:
            async with self.lock:
                try:
                    if self.changed is not None:
                        await self.changed(1)
                    return await self._work(self._execute, operation, *args)
                finally:
                    if self.changed is not None and not self.closing:
                        await self.changed(0)
        finally:
            self.busy = False

    def _execute(self, operation, *args):
        try:
            return getattr(self, "_" + operation)(*args)
        except (ValueError, TypeError, OverflowError) as exc:
            return OperationFailure("memory.invalid", str(exc))
        except sqlite3.Error:
            return OperationFailure("memory.storage", "Memory storage operation failed; inspect the database before retrying")

    @staticmethod
    def _record(row):
        # Damaged payloads are storage failures, not bad caller input.
        try:
            result, _ = canonical(json.loads(row[4]))
            if result["record_id"] != row[1] or result["kind"] != row[2] or result["source_kind"] != row[3]:
                raise ValueError("Record index mismatch")
            if type(row[0]) is not int or row[0] <= 0:
                raise ValueError("Invalid sequence")
            timestamp = datetime.fromisoformat(row[5])
            if timestamp.tzinfo is None:
                raise ValueError("Invalid stored_at")
        except (ValueError, TypeError, OverflowError) as exc:
            raise sqlite3.DatabaseError("Invalid stored record") from exc
        return dict(result, sequence=row[0], stored_at=timestamp.astimezone(timezone.utc).isoformat())

    def _put(self, record):
        value, payload = canonical(record)
        connection = self.connection
        with _lifecycle.transaction(connection):
            if self.lifecycle is not None and self.lifecycle.inactive(value["record_id"]):
                return OperationFailure("memory.inactive", "The requested record is no longer active")
            row = connection.execute("SELECT * FROM records WHERE record_id = ?", (value["record_id"],)).fetchone()
            if row is not None:
                result = self._record(row)
                if any(result[k] != v for k, v in value.items()):
                    result = OperationFailure("memory.conflict", "record_id already contains different content")
            else:
                row = self._insert_record(value, payload)
                result = self._record(row)
            return result

    def _insert_record(self, value, payload):
        cursor = self.connection.execute("INSERT INTO records(record_id,kind,source_kind,payload,stored_at) VALUES(?,?,?,?,?)",
                                         (value["record_id"], value["kind"], value["source_kind"], payload,
                                          datetime.now(timezone.utc).isoformat()))
        return self.connection.execute("SELECT * FROM records WHERE sequence = ?", (cursor.lastrowid,)).fetchone()

    def _get(self, record_id):
        identifier(record_id)
        if self.lifecycle is not None and self.lifecycle.inactive(record_id):
            return OperationFailure("memory.inactive", "The requested record is no longer active")
        row = self.connection.execute("SELECT * FROM records WHERE record_id = ?", (record_id,)).fetchone()
        return self._record(row) if row is not None else OperationFailure("memory.not_found", "Unknown record_id")

    def _query(self, kind, source_kind, after, limit):
        filters(kind, source_kind, after, limit)
        active = _lifecycle.ACTIVE if self.lifecycle is not None else ""
        rows = self.connection.execute(f"""SELECT * FROM records WHERE sequence > ?
            AND (? IS NULL OR kind = ?) AND (? IS NULL OR source_kind = ?)
            {active} ORDER BY sequence LIMIT ?""", (after, kind, kind, source_kind, source_kind, limit + 1)).fetchall()
        records = [self._record(row) for row in rows[:limit]]
        return {"records": records, "after": records[-1]["sequence"] if records else after,
                "has_more": len(rows) > limit}

    def _search(self, concepts, kind, source_kind, limit):
        filters(kind, source_kind, 0, limit)
        active = _lifecycle.ACTIVE if self.lifecycle is not None else ""
        rows = self.connection.execute(f"""SELECT * FROM records
            WHERE (? IS NULL OR kind = ?) AND (? IS NULL OR source_kind = ?)
            {active} ORDER BY sequence LIMIT ?""", (kind, kind, source_kind, source_kind, _SEARCH_ROW_LIMIT + 1)).fetchall()
        if len(rows) > _SEARCH_ROW_LIMIT:
            return OperationFailure("memory.search_capacity", "Search exceeds 4096 eligible records")
        matches = []
        for row in rows:
            result = match_record(self._record(row), concepts)
            if result is not None:
                matches.append(result)
        matches.sort(key=lambda item: (-item["primary_matches"], item["sequence"]))
        return {"matches": matches[:limit]}

    def _supersede(self, command_id, record_id, replacement):
        return self.lifecycle.supersede(command_id, record_id, replacement, self._insert_record)

    def _forget(self, command_id, record_id):
        return self.lifecycle.forget(command_id, record_id)

    def _get_change(self, command_id):
        return self.lifecycle.get_change(command_id)

    def _references(self, record_ids):
        return self.lifecycle.references(record_ids)

    async def stop(self):
        self.ready = False
        self.closing = True
        if self.stop_task is None:
            self.stop_task = asyncio.create_task(self._close())
        await settled(self.stop_task)

    async def _close(self):
        async with self.lock:
            if self.pool is not None:
                try:
                    if self.connection is not None:
                        await self._work(self.connection.close)
                finally:
                    # All submitted work has settled before this nonblocking join.
                    self.pool.shutdown(wait=True)
                    self.pool = self.connection = None

"""Own a local SQLite schedule and serialize explicitly registered intervals."""

# SPDX-License-Identifier: Apache-2.0
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
import re
import sqlite3

from nymph_toolkit.contracts import OperationFailure

APPLICATION_ID = 0x4E544B54
FORMAT_VERSION = 1
MAX_SEQUENCE = 2**63 - 1
SCHEDULES_SCHEMA = """CREATE TABLE schedules (
    sequence INTEGER PRIMARY KEY,
    schedule_id TEXT NOT NULL UNIQUE,
    start_utc TEXT NOT NULL,
    end_utc TEXT NOT NULL,
    CHECK (length(start_utc) = 27 AND length(end_utc) = 27 AND start_utc < end_utc)
)"""
STAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def _utc_stamp(value):
    if type(value) is not str or not STAMP.fullmatch(value):
        raise ValueError("Time requires seconds and an explicit RFC 3339 offset")
    value = datetime.fromisoformat(value).astimezone(UTC)
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _interval(start, end):
    start, end = _utc_stamp(start), _utc_stamp(end)
    if start >= end:
        raise ValueError("End must be later than start")
    return start, end


def registration(schedule_id, start, end):
    if (type(schedule_id) is not str or not schedule_id or schedule_id != schedule_id.strip()
            or "\x00" in schedule_id or len(schedule_id.encode("utf-8")) > 128):
        raise ValueError("Schedule ID must be trimmed nonempty text of at most 128 UTF-8 bytes")
    return schedule_id, *_interval(start, end)


def query_window(start, end, after, limit):
    if type(after) is not int or not 0 <= after <= MAX_SEQUENCE:
        raise ValueError("after must be an integer in 0..2^63-1")
    if type(limit) is not int or not 1 <= limit <= 64:
        raise ValueError("limit must be an integer in 1..64")
    return *_interval(start, end), after, limit


class Store:
    def __init__(self, path):
        if type(path) is not str or not Path(path).is_absolute():
            raise ValueError("Calendar path must be an absolute file path")
        self.path = Path(path).resolve()

    def initialize(self):
        with closing(sqlite3.connect(self.path, timeout=1.0)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            identity = connection.execute("PRAGMA application_id").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            # GLOB treats the underscore in SQLite's reserved prefix literally.
            # An unmarked database with any application object belongs to its creator.
            user_object = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE lower(name) NOT GLOB 'sqlite_*' LIMIT 1",
            ).fetchone()
            if identity == 0 and version == 0 and user_object is None:
                connection.execute(SCHEDULES_SCHEMA)
                connection.execute(f"PRAGMA application_id={APPLICATION_ID}")
                connection.execute(f"PRAGMA user_version={FORMAT_VERSION}")
            elif identity != APPLICATION_ID or version != FORMAT_VERSION:
                raise ValueError("Calendar database identity or version differs")
            columns = [(row[1], row[2]) for row in connection.execute("PRAGMA table_info(schedules)")]
            stored_schema = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='schedules'",
            ).fetchone()
            expected_schema = " ".join(SCHEDULES_SCHEMA.split()).casefold()
            actual_schema = "" if stored_schema is None else " ".join(stored_schema[0].split()).casefold()
            if (columns != [("sequence", "INTEGER"), ("schedule_id", "TEXT"),
                            ("start_utc", "TEXT"), ("end_utc", "TEXT")]
                    or actual_schema != expected_schema
                    or connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]):
                raise sqlite3.DatabaseError("Calendar database schema or integrity check failed")

    def _connect(self, mode):
        return sqlite3.connect(f"{self.path.as_uri()}?mode={mode}", uri=True, timeout=1.0)

    @staticmethod
    def _schedule(row):
        sequence, schedule_id, start, end = row
        return dict(schedule_id=schedule_id, start=start, end=end, sequence=sequence)

    def register(self, schedule_id, start, end):
        with closing(self._connect("rw")) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            prior = connection.execute(
                "SELECT sequence, schedule_id, start_utc, end_utc FROM schedules WHERE schedule_id=?",
                (schedule_id,),
            ).fetchone()
            if prior is not None:
                if prior[2:] != (start, end):
                    return OperationFailure("calendar.conflict", "Schedule ID already has a different interval")
                return self._schedule(prior)
            new = connection.execute(
                "INSERT INTO schedules (schedule_id, start_utc, end_utc) VALUES (?, ?, ?)",
                (schedule_id, start, end),
            )
            return self._schedule((new.lastrowid, schedule_id, start, end))

    def query(self, start, end, after, limit):
        with closing(self._connect("ro")) as connection:
            rows = connection.execute("""
                SELECT sequence, schedule_id, start_utc, end_utc
                FROM schedules
                WHERE sequence > ? AND start_utc < ? AND end_utc > ?
                ORDER BY sequence
                LIMIT ?
            """, (after, end, start, limit + 1)).fetchall()
        page = [self._schedule(row) for row in rows[:limit]]
        return {
            "schedules": page,
            "after": page[-1]["sequence"] if page else after,
            "has_more": len(rows) > limit,
        }

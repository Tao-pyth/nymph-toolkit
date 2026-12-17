"""Bounded, change-only observation history for one adapter generation."""

# SPDX-License-Identifier: Apache-2.0
from collections import deque
from copy import deepcopy
from datetime import UTC, datetime
import json
import time
from uuid import uuid4

from nymph_toolkit.contracts import OperationFailure


def utc(value):
    return datetime.fromtimestamp(value, UTC).isoformat().replace("+00:00", "Z")


def size(value):
    return len(json.dumps(value, ensure_ascii=True).encode())


class History:
    max_count = 4096
    max_bytes = 16 * 1024 * 1024
    lifetime = 900

    def __init__(self, context, run_id):
        self.identity = dict(run_id=run_id, generation=context.generation, module_id=context.module_id)
        self.budget = context.settings.max_frame_bytes // 2
        self.sequence = self.floor = self.used = self.dropped = 0
        self.events = deque()
        self.current = {}
        self.windows = {}
        self.stale = False

    def cursor(self, position=None):
        return dict(self.identity, sequence=self.sequence if position is None else position)

    def reset(self):
        self.current.clear()
        self.stale = False
        self.windows.clear()
        self.events.clear()
        self.used = 0
        self.sequence += 1
        self.floor = self.sequence

    def expire(self, now, tick=None):
        if tick is None:
            tick = time.monotonic()
        # UTC can move backwards. Keep only the contiguous suffix following
        # the last expired change, independent of refreshed current values.
        floor = self.floor
        for (expiry, deadline), _, record in reversed(self.events):
            if expiry <= now or deadline <= tick:
                floor = record["sequence"]
                break
        while self.events and (self.events[0][2]["sequence"] <= floor
                               or len(self.events) > self.max_count or self.used > self.max_bytes):
            _, length, record = self.events.popleft()
            self.used -= length
            self.floor = record["sequence"]
            self.dropped += 1
        for key, ((expiry, deadline), _) in list(self.current.items()):
            if expiry <= now or deadline <= tick:
                del self.current[key]
                if key == "foreground":
                    self.windows.clear()
                self.stale = True

    def append(self, now, app, result, grants, triggered=False, *, tick=None):
        if tick is None:
            tick = time.monotonic()
        status, value = result
        data = {}
        if app is None:
            key = "foreground"
            kind = "desktop.window.foreground"
            api = "GetForegroundWindow"
            if value is None:
                relevant = [g for g in grants.values() if g.scope == "foreground"]
            else:
                app = value[0]
                relevant = [grants[app, "foreground"]]
                if value not in self.windows and len(self.windows) >= 256:
                    self.windows.pop(next(iter(self.windows)))
                data = dict(app_id=app, window_id=self.windows.setdefault(value, uuid4().hex))
        else:
            key = ("presence", app)
            relevant = [grants[app, "presence"]]
            api = "EnumWindows"
            kind = "desktop.app.presence"
            data = dict(app_id=app)
            if status == "observed":
                data["present"] = value
        previous = self.current.get(key, (None, {}))[1]
        changed = previous.get("data") != data or previous.get("quality", {}).get("status") != status
        if changed:
            self.sequence += 1
        expires = min([now + self.lifetime] + [g.until for g in relevant if g.until is not None])
        record = {
            "schema_version": 1, "sequence": self.sequence if changed else previous["sequence"],
            "observation_id": uuid4().hex, "kind": kind, "observed_at": utc(now),
            "expires_at": utc(expires), "data": data, "quality": {"status": status},
            "source": dict(self.identity, package_id="ntk.desktop", api=api,
                           method="event_query" if triggered else "query"),
            "authorization": [{"scope": g.scope, "grant_id": g.token, "revision": g.revision}
                              for g in relevant],
        }
        expiry = (expires, tick + self.lifetime)
        self.current[key] = (expiry, record)
        if changed:
            if key != "foreground" and status == "observed":
                if value:
                    record = dict(record, kind="desktop.app.appeared")
                elif previous.get("data", {}).get("present") is True:
                    record = dict(record, kind="desktop.app.disappeared")
            length = size(record)
            self.events.append((expiry, length, record))
            self.used += length
        self.expire(now, tick)

    def read(self, cursor, limit):
        if (type(limit) is not int or not 1 <= limit <= 128 or type(cursor) is not dict
                or type(cursor.get("sequence")) is not int or cursor.keys() != self.cursor().keys()):
            return OperationFailure("desktop.invalid", "Use the snapshot cursor and limit 1..128")
        position = cursor["sequence"]
        if cursor != self.cursor(position) or not self.floor <= position <= self.sequence:
            return {"status": "gap_detected", "events": [], "cursor": None}
        items = []
        remaining = self.budget
        for _, length, record in self.events:
            if record["sequence"] > position:
                if len(items) >= limit or length > remaining:
                    break
                items.append(deepcopy(record))
                position = record["sequence"]
                remaining -= length
        return dict(events=items, cursor=self.cursor(position))

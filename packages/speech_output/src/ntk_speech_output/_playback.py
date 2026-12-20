"""認可と同じ排他区間で順序を確定する。通信の待機タスクには依存しない。"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field, replace

from .contract import (KINDS, MAX_REV, MS, REASONS, Clock, Engine, Event, Job, Key,
                       Probe, _StopReceipt, fresh, valid_probe)

TERMINAL = {"completed", "failed", "cancelled", "unknown"}
EMPTY = Probe(1, (), (), (), False, False)


@dataclass
class Entry:
    key: Key
    grant: str
    fingerprint: bytes
    policy: int
    start_by: int
    valid_until: int
    voice: str
    device: str
    inventory: int
    state: str | None = None
    refusal: object = None
    revision: int = 0
    reason: str | None = None
    effect: str = "none"
    stop: str = "none"
    blocked: bool = False
    committed: int | None = None
    cause: str | None = None
    stopped: int | None = None
    finished: int | None = None

    def record(self):
        return dict(output_generation=self.key.output_generation,
                    utterance_id=self.key.utterance_id, revision=self.revision,
                    state=self.state, reason=self.reason, effect=self.effect,
                    stop=self.stop, blocked=self.blocked)

    def change(self, state, now, reason=None):
        self.state, self.reason = state, reason
        self.revision += 1
        if state in TERMINAL:
            self.finished = now


@dataclass
class Slot:
    entry: Entry
    events: dict[int, Event] = field(default_factory=dict)
    next_seq: int = 1
    natural: bool = False
    idle: bool = False
    released: bool = False
    receipt: _StopReceipt | None = None


class Playback:
    def __init__(self, engine: Engine, clock: Clock):
        self.engine, self.clock = engine, clock
        self.lock = threading.RLock()
        self.slot: Slot | None = None
        # 単一枠を解放した後も、静止が未確認の対象を忘れない。
        self.awaiting_idle: Key | None = None
        self.pending: Entry | None = None
        self.muted = True
        self.quarantined = False
        self.enabled = False
        self.inventory = EMPTY
        self.stop = "none"
        self.policy = 1
        self.generation = fresh()
        self.secret = secrets.token_bytes(32)
        self.last_release_ns = None

    @property
    def blocked(self):
        return self.quarantined or self.stop == "pending"

    def switch(self):
        return dict(output_generation=self.generation, muted=self.muted,
                    policy_revision=self.policy, blocked=self.blocked, stop=self.stop)

    def invalidate(self, cause, now, *, mute=True):
        self.policy = min(MAX_REV, self.policy + 1)
        self.muted |= mute or self.policy == MAX_REV
        if self.pending:
            self.cancel(self.pending, cause, now)
        if self.slot:
            self.cancel(self.slot.entry, cause, now)

    def _isolate(self):
        if not self.quarantined:
            self.quarantined = True
            self.invalidate("interrupted", self.clock())

    def update_inventory(self, probe):
        old = self.inventory
        valid = valid_probe(probe)
        if not valid or not probe.usable:
            version = max(old.inventory_revision, probe.inventory_revision) if valid else old.inventory_revision
            probe = replace(EMPTY, inventory_revision=version,
                            locked=probe.locked if valid else old.locked)
        changed = (old.voices, old.devices) != (probe.voices, probe.devices)
        if (probe.inventory_revision < old.inventory_revision or
                (old.usable and probe.usable and changed
                 and probe.inventory_revision == old.inventory_revision)):
            probe = replace(EMPTY, inventory_revision=old.inventory_revision)
        self.inventory = probe
        if probe != old and (old.usable or probe.locked):
            reason = ("locked" if probe.locked else
                      "voice_missing" if not probe.voices and probe.devices else "device_lost")
            self.invalidate(reason, self.clock())

    def conditions(self, e, now):
        if now >= e.start_by:
            return "expired"
        if e.policy != self.policy:
            return "stale"
        if self.muted:
            return "muted"
        p = self.inventory
        if p.locked:
            return "locked"
        if not p.usable or self.blocked or not self.enabled:
            return "blocked"
        if e.voice not in {i.id for i in p.voices}:
            return "voice_missing"
        if e.device not in {i.id for i in p.devices} or e.inventory != p.inventory_revision:
            return "device_changed"
        return None

    def accept(self, e, text, now):
        self.stop = "none"
        self.slot = Slot(e)
        e.change("accepted", now)
        receipt = e.record()
        job = Job(e.key, text, e.voice, e.device, e.inventory, e.start_by)
        try:
            result = self.engine.start(job, self.try_commit, self.emit)
        except Exception:
            # 引受けの有無が不明。例外文には本文を含み得るので外へ出さない。
            result = None
        if result == "rejected" and e.committed is None:
            if e.finished is None:
                e.change("failed", now, "engine_rejected")
            self.slot = None
        elif result != "prepared":
            self._unknown(e, now, "engine_fault")
        return receipt

    def try_commit(self, key, fresh_probe):
        with self.lock:
            if not self.slot or key != self.slot.entry.key:
                return "deny"
            e = self.slot.entry
            if e.finished is not None or e.committed is not None:
                return "deny"
            self.update_inventory(fresh_probe)
            now = self.clock()
            error = self.conditions(e, now)
            if error or e.finished is not None:
                self.cancel(e, "start_expired" if error == "expired" else "revoked", now)
                return "deny"
            # ここから先は音が出た可能性がある。queued だけで playing とは言えない。
            e.committed, e.effect = now, "possible"
            e.revision += 1
            return "allow_once"

    @staticmethod
    def _deadline(e):
        if e.committed is None:
            return e.start_by, "start_expired"
        limit = e.committed + 30_000 * MS
        if e.valid_until < limit:
            return e.valid_until, "source_invalid"
        return limit, "run_limit"

    def cancel(self, e, cause, now):
        if e.finished is not None or e.stopped is not None:
            return
        # 監視より先にロック・訂正等が届いても、成立済みの期限が先着する。
        deadline, expiry = self._deadline(e)
        if now >= deadline:
            now, cause = deadline, expiry
        e.cause, e.stopped = cause, now
        if e is self.pending:
            self.pending = None
        if e.committed is None:
            e.change("cancelled", now, cause)
        else:
            self.stop = e.stop = "pending"
            e.blocked = True
            e.change("stopping", now, cause)
            self.slot.idle = False
        if self.slot and self.slot.entry is e:
            self._send_stop()

    def _send_stop(self):
        slot = self.slot
        if slot.receipt is not None:
            return
        if slot.entry.committed is not None:
            self.awaiting_idle = slot.entry.key
        if slot.released:
            return
        # 呼出しの開始とエンジンの受理を分ける。再入しても命令は一度だけ。
        slot.receipt = _StopReceipt(slot.entry.key, max(slot.events, default=0))
        try:
            slot.receipt.request(self.engine)
        except Exception:
            # 命令エラーでも独立の静止証拠は届き得る。期限を更新しない。
            pass

    def _unknown(self, e, now, reason):
        if e.finished is None:
            e.blocked = True
            self.stop = e.stop = "unconfirmed"
            e.change("unknown", now, reason)
            self._send_stop()
        self._isolate()

    def tick(self):
        with self.lock:
            now = self.clock()
            if self.pending and now >= self.pending.start_by:
                self.cancel(self.pending, "start_expired", now)
            if not self.slot:
                return
            e = self.slot.entry
            if e.finished is not None:
                if now > e.finished + 1000 * MS:
                    self._isolate()
                return
            deadline, cause = self._deadline(e)
            if now >= deadline and e.stopped is None:
                self.cancel(e, cause, deadline)
            if e.state == "stopping" and now > e.stopped + 1000 * MS:
                self._unknown(e, now, "stop_timeout")

    def emit(self, event: Event):
        with self.lock:
            slot = self.slot
            if not slot or event.key != slot.entry.key:
                return
            self.tick()
            e = slot.entry
            now = self.clock()
            # 受信側の時計で期限を判定する。worker の過去時刻で隔離は解除しない。
            if (type(event.seq) is not int or event.seq < 1
                    or event.kind not in KINDS or type(event.monotonic_ns) is not int
                    or not 0 <= event.monotonic_ns <= now
                    or event.reason is not None and event.reason not in REASONS):
                self._unknown(e, now, "evidence_missing")
                return
            if event.seq in slot.events:
                if slot.events[event.seq] != event:
                    self._unknown(e, now, "evidence_missing")
                return
            slot.events[event.seq] = event
            # 障害と機器消失は欠番待ちにしない。成功の証拠だけを順序通りに照合する。
            if event.kind == "device_lost" and e.finished is None:
                self.update_inventory(EMPTY)
            if event.kind == "fault" and e.finished is None:
                if e.committed is None:
                    e.change("failed", now, "engine_fault")
                else:
                    self._unknown(e, now, "engine_fault")
            while slot.next_seq in slot.events:
                self._observe(slot, slot.events[slot.next_seq], now)
                slot.next_seq += 1
            if slot.released and e.finished is not None:
                self.slot = None
                self.last_release_ns = now

    def _observe(self, slot, event, now):
        e, kind = slot.entry, event.kind
        if kind == "released":
            slot.released = True
            if e.finished is None:
                self._unknown(e, now, "evidence_missing")
            return
        if (e.finished is None and e.committed is not None
                and event.monotonic_ns < e.committed
                and kind in ("queued", "playback_observed", "idle_confirmed", "natural_end")):
            self._unknown(e, now, "evidence_missing")
            return
        if kind == "idle_confirmed" and self.awaiting_idle == e.key:
            # fault から直接 unknown に進んだ場合も、停止受理後の再照合が必要。
            # 遅れて届いた静止は終了時の安全確認にだけ使い、終端や隔離は戻さない。
            since = e.stopped if e.stopped is not None else e.finished
            if (not slot.released and slot.receipt is not None and slot.receipt.covers(event)
                    and since is not None and event.monotonic_ns >= since):
                self.awaiting_idle = None
                if e.state == "stopping" and now <= e.stopped + 1000 * MS:
                    self.stop = e.stop = "confirmed"
                    e.blocked = False
                    e.change("cancelled", now, e.cause)
            return
        if e.finished is not None:
            return
        if kind == "rejected_before_submit":
            if e.effect == "observed":
                self._unknown(e, now, "evidence_missing")
                return
            if e.stopped is not None:
                return
            e.effect = "none"
            e.change("failed", now, "engine_rejected")
        elif kind == "synthesizing" and e.state == "accepted":
            e.change("synthesizing", now)
        elif e.committed is None:
            if kind in ("queued", "playback_observed", "natural_end", "idle_confirmed"):
                self._unknown(e, now, "evidence_missing")
        elif kind == "playback_observed" and e.effect != "observed":
            e.effect = "observed"
            e.change("stopping" if e.stopped is not None else "playing", now, e.reason)
        elif e.stopped is None and kind in ("idle_confirmed", "natural_end"):
            slot.natural |= kind == "natural_end"
            slot.idle |= kind == "idle_confirmed"
            if slot.natural and slot.idle:
                e.change("completed", now)

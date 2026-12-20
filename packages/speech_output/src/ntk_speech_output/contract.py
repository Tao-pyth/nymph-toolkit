"""SO-01 v1.0 の JSON 境界と、SO-03 が実装する無音準備・投入・観測の境界。"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hmac
import itertools
import re
import secrets
import threading
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal, NamedTuple, Protocol

from nymph_toolkit.contracts import ContractKey, ContractSpec, OperationMode, OperationSpec

MS = 1_000_000
MAX_REV = 2**53 - 1
RIGHTS = dict(speak="play_once", cancel="stop_own", status="read_own",
              capabilities="inspect", mute="silence", unmute="enable")
CONTRACT = ContractSpec(ContractKey("ntk.speech.output", "1"),
                        tuple(OperationSpec(op, OperationMode.ASYNC) for op in RIGHTS))
OBSERVATIONS = ("synthesis", "playback", "engine_idle", "endpoint_idle")
KINDS = ("synthesizing", "queued", "playback_observed", "natural_end",
         "idle_confirmed", "rejected_before_submit", "device_lost", "fault", "released")
REASONS = ("user_cancel", "revoked", "display_changed", "source_invalid", "muted",
           "locked", "suspended", "device_lost", "voice_missing", "interrupted",
           "shutdown", "start_expired", "run_limit", "engine_rejected", "engine_fault",
           "stop_timeout", "stop_failed", "evidence_missing")


class Key(NamedTuple):
    output_generation: str
    utterance_id: str
    attempt_id: str


@dataclass(frozen=True)
class Job:
    key: Key
    text: str = field(repr=False)
    voice_id: str
    device_id: str
    inventory_revision: int
    start_deadline_ns: int


@dataclass(frozen=True)
class Item:
    id: str
    label: str


@dataclass(frozen=True)
class Probe:
    inventory_revision: int
    devices: tuple[Item, ...]
    voices: tuple[Item, ...]
    observations: tuple[str, ...]
    locked: bool
    usable: bool


# LOCAL 内の生成順。時計は期限用で、同一 tick 内の因果関係を表せない。
# カウンタは参照を保持しない。対象の識別と欠番検査には従来通り key と seq を使う。
_orders = itertools.count()
_order_lock = threading.Lock()
_accepting = threading.local()


def _order():
    with _order_lock:
        return next(_orders)


@dataclass(frozen=True)
class Event:
    key: Key
    seq: int
    monotonic_ns: int
    kind: str
    reason: str | None = None

    def __post_init__(self):
        # 受信時の採番では送信待ちの旧証拠を区別できない。観測した時点で
        # 不変の通知を作り、配送時に再構築しない。契約フィールドには含めない。
        object.__setattr__(self, "_created", _order())


def _accept_stop(key, last_seq):
    """同期の request_stop 内で、対象をラッチした時点の採番済み範囲を確定する。"""
    receipt = getattr(_accepting, "receipt", None)
    if receipt is not None and receipt.key == key and receipt.accepted is None:
        receipt.through = max(receipt.through, last_seq)
        receipt.accepted = _order()


@dataclass
class _StopReceipt:
    key: Key
    through: int
    accepted: int | None = None

    def request(self, engine):
        # 受理口はこの同期呼出しだけに限定。worker の完了は待たない。
        previous = getattr(_accepting, "receipt", None)
        _accepting.receipt = self
        try:
            result = engine.request_stop(self.key)
            if result in ("requested", "already_idle"):
                # 受理点を直接記録しないエンジンでも、正常応答より後に生成された
                # 証拠なら順序が確か。uncertain や例外だけで受理を補わない。
                _accept_stop(self.key, self.through)
        finally:
            _accepting.receipt = previous

    def covers(self, event: Event):
        return (self.accepted is not None and event.key == self.key
                and event.seq > self.through and event._created > self.accepted)


Commit = Callable[[Key, Probe], Literal["allow_once", "deny"]]
Emit = Callable[[Event], None]
Clock = Callable[[], int]


class Engine(Protocol):
    name: Literal["mock", "sapi"]

    async def probe(self) -> Probe: ...

    # start は準備を引き受けるだけ。worker は出音し得る API の直前で一度だけ
    # try_commit し、deny なら投入せず released を返す。ここで worker を待たない。
    def start(self, job: Job, try_commit: Commit, emit: Emit) -> Literal["prepared", "rejected"]: ...

    # requested / already_idle は静止の証明にならない。停止対象を再照合した
    # idle_confirmed を emit し、本文と関連付けを破棄してから released で閉じる。
    def request_stop(self, key: Key) -> Literal["requested", "already_idle", "uncertain"]: ...

    async def close(self, deadline_ns: int) -> Literal["released", "uncertain"]: ...


def fresh(occupied=(), size=16) -> str:
    while (value := secrets.token_hex(size)) in occupied:
        pass
    return value


def string(value, limit):
    return (type(value) is str and 0 < len(value) <= limit and value.strip() == value
            and not any(unicodedata.category(c) in ("Cc", "Cs") for c in value)
            and len(value.encode()) <= limit)


def ident(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{32}", value) is not None


def revision(value):
    return type(value) is int and 1 <= value <= MAX_REV


def valid_probe(p):
    if (type(p) is not Probe or not revision(p.inventory_revision)
            or type(p.usable) is not bool or type(p.locked) is not bool
            or type(p.observations) is not tuple
            or not all(o in OBSERVATIONS for o in p.observations)):
        return False
    for items in (p.voices, p.devices):
        if (type(items) is not tuple or len(items) > 16
                or not all(type(i) is Item and ident(i.id) and string(i.label, 64) for i in items)
                or len({i.id for i in items}) != len(items)):
            return False
    return True


# dict の受信順は署名に影響させない。LOCAL でも bool は整数として扱わず、
# 入れ子を含め呼出側の可変コンテナを保持しない。
ORIGIN = dict(dialogue_provider=lambda s: string(s, 128),
              cognition_provider=lambda s: string(s, 128),
              conversation_id=lambda s: string(s, 128),
              turn=lambda n: type(n) is int and 1 <= n <= 24,
              display_revision=revision,
              reply_kind=lambda s: type(s) is str and s in (
                  "answered", "clarify", "insufficient_evidence"),
              source_set_id=ident)
BASE = dict(output_generation=ident)
TARGET = dict(**BASE, utterance_id=ident)
SCHEMAS = dict(capabilities=BASE, mute=BASE, unmute=dict(**BASE, expected_policy_revision=revision),
               status=TARGET, cancel=TARGET,
               speak=dict(**TARGET, grant_id=ident, policy_revision=revision, origin=ORIGIN,
                          text=lambda s: string(s, 512), voice_id=ident, device_id=ident,
                          inventory_revision=revision))


def snapshot(schema, raw):
    if (type(raw) is not dict or len(raw) != len(schema)
            or not all(type(k) is str for k in raw) or raw.keys() != schema.keys()):
        raise ValueError
    result = {}
    for key, check in schema.items():
        value = raw[key]
        if isinstance(check, dict):
            value = snapshot(check, value)
        elif not check(value):
            raise ValueError
        result[key] = value
    return result


def _encode(value):
    if isinstance(value, dict):
        tag, body = b"o", b"".join(map(_encode, value.values()))
    elif type(value) is int:
        tag, body = b"i", str(value).encode("ascii")
    else:
        tag, body = b"s", value.encode()
    return tag + len(body).to_bytes(4, "big") + body


def digest(secret, operation, fields):
    return hmac.digest(secret, _encode(operation) + _encode(fields), "sha256")

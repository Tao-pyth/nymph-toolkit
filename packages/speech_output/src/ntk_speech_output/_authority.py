"""ホスト所有の起動別台帳。UI の発行口と出力側の検証口は別々に渡す。"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hmac
import secrets
from copy import deepcopy
from dataclasses import asdict, dataclass, field

from nymph_toolkit.contracts import OperationFailure, TemporaryUnavailable

from ._playback import Entry, Playback
from .contract import MAX_REV, MS, RIGHTS, SCHEMAS, Key, digest, fresh, ident, snapshot


def failure(code):
    if code in ("busy", "full"):
        return TemporaryUnavailable("speech." + code)
    return OperationFailure("speech." + code, "音声操作を受け付けられません。")


@dataclass(frozen=True)
class Source:
    provider: str
    conversation: str
    turn: int
    until_ns: int
    fixture: bool
    local_read_aloud: bool
    discord: bool = False


@dataclass(frozen=True)
class Display:
    dialogue: str
    cognition: str
    conversation: str
    turn: int
    revision: int
    kind: str
    reply: str = field(repr=False)
    sources: tuple[Source, ...]
    evidence_turn: int | None = None

    def allowed(self, now):
        turns = set()
        for source in self.sources:
            if (source.fixture is not True or source.local_read_aloud is not True
                    or source.discord is not False or source.provider != self.dialogue
                    or source.conversation != self.conversation or now >= source.until_ns
                    or type(source.turn) is not int or not 1 <= source.turn <= self.turn):
                return False
            turns.add(source.turn)
        if self.turn not in turns:
            return False
        if self.kind == "answered":
            return (type(self.evidence_turn) is int and self.evidence_turn in turns
                    and self.evidence_turn < self.turn)
        return self.kind in ("clarify", "insufficient_evidence")


@dataclass
class Proof:
    operation: str
    target: str | None
    fingerprint: bytes
    expires: int
    result: object = None


class Authority(Playback):
    # 1 起動につき主体・要求元・出力先は各 1 個だけ。セッションの切替えは
    # 新しい台帳で行う。subject や rights は JSON の値から決して復元しない。
    def __init__(self, engine, clock):
        super().__init__(engine, clock)
        self.owner = None
        self.rights = frozenset()
        self.session_until = 0
        self.entries = {}
        self.events = {}
        self.ids = set()
        self.proofs = {}
        self.display = None
        self.display_revision = 0
        self.uncertain = False

    def _fingerprint(self, operation, values):
        # 主体・両端の起動世代は seal 後固定。世代鍵を共有する他の台帳はない。
        # 用途も分けることで、将来別用途の証明を導入しても転用できない。
        return digest(self.secret, "local_read_aloud/" + operation, values)

    def number(self):
        value = fresh(self.ids)
        self.ids.add(value)
        return value

    def tick(self):
        with self.lock:
            super().tick()
            now = self.clock()
            if self.enabled and now >= self.session_until:
                self.enabled = False
                self.invalidate("revoked", now)
            for token in tuple(self.proofs):
                if now >= self.proofs[token].expires:
                    del self.proofs[token]

    def _saturated(self, op):
        reserved = ("cancel", "mute")
        if len(self.proofs) >= 64:
            return True
        return op not in reserved and sum(
            p.operation not in reserved for p in self.proofs.values()) >= 56

    def _mint(self, op, values, now, until):
        if self._saturated(op):
            return failure("busy")
        proof = fresh(self.proofs, 32)
        check = self._fingerprint(op, values)
        self.proofs[proof] = Proof(op, values.get("utterance_id"), check,
                                   min(now + 2000 * MS, until, self.session_until))
        return dict(proof=proof, **values)

    def select(self, generation, event_id, voice, device):
        with self.lock:
            self.tick()
            now = self.clock()
            if generation != self.generation:
                return failure("stale_generation")
            if not self.enabled or now >= self.session_until or "play_once" not in self.rights:
                return failure("denied")
            if not all(map(ident, (event_id, voice, device))):
                return failure("invalid")
            d = self.display
            if d is None or not d.allowed(now):
                return failure("source_invalid")
            prior = self.events.get(event_id)
            if not prior:
                if self.uncertain or self.blocked:
                    return failure("blocked")
                if self.muted:
                    return failure("muted")
                if len(self.entries) >= 1024:
                    return failure("full")
                if self.pending or self._saturated("speak"):
                    return failure("busy")
            if prior:
                uid, grant, source_id = prior
            else:
                uid = fresh(self.ids)
                grant = fresh(self.ids | {uid})
                source_id = fresh(self.ids | {uid, grant})
            origin = dict(dialogue_provider=d.dialogue, cognition_provider=d.cognition,
                          conversation_id=d.conversation, turn=d.turn, display_revision=d.revision,
                          reply_kind=d.kind, source_set_id=source_id)
            values = dict(output_generation=generation, utterance_id=uid, grant_id=grant,
                          policy_revision=self.policy, origin=origin, text=d.reply,
                          voice_id=voice, device_id=device,
                          inventory_revision=self.inventory.inventory_revision)
            try:
                values = snapshot(SCHEMAS["speak"], values)
            except ValueError:
                return failure("invalid")
            fingerprint = self._fingerprint("speak", values)
            if prior:
                entry = self.entries[uid]
                if not hmac.compare_digest(fingerprint, entry.fingerprint):
                    return failure("id_conflict")
                if now >= entry.start_by:
                    return failure("expired")
            else:
                self.ids.update((uid, grant, source_id))
                until = min(self.session_until, *(s.until_ns for s in d.sources))
                entry = Entry(Key(generation, uid, self.number()), grant, fingerprint,
                              self.policy, min(now + 5000 * MS, until), until, voice,
                              device, self.inventory.inventory_revision)
                self.events[event_id] = uid, grant, source_id
                self.entries[uid] = self.pending = entry
                if error := self.conditions(entry, now):
                    entry.refusal = failure(error)
                    self.pending = None
                    return entry.refusal
            return self._mint("speak", values, now, entry.start_by)

    def issue(self, op, generation, fields):
        with self.lock:
            self.tick()
            now = self.clock()
            if (op == "speak" or op not in RIGHTS or not self.enabled
                    or now >= self.session_until or RIGHTS[op] not in self.rights):
                return failure("denied")
            if generation != self.generation:
                return failure("stale_generation")
            try:
                values = snapshot(SCHEMAS[op], dict(output_generation=generation, **fields))
            except (TypeError, ValueError):
                return failure("invalid")
            # 失効は通信証明や一般 RPC の空きを待たない。RPC 側は二度禁止せず
            # 受理済みの結果を読む。監視の検知時刻で停止期限を延ばさないためでもある。
            if op == "mute":
                self.invalidate("muted", now)
            if op == "cancel":
                entry = self.entries.get(values["utterance_id"])
                if entry and entry.refusal is None:
                    self.cancel(entry, "user_cancel", now)
            result = self._mint(op, values, now, self.session_until)
            if isinstance(result, dict):
                if op == "mute":
                    self.proofs[result["proof"]].result = self.switch()
                elif op == "cancel":
                    self.proofs[result["proof"]].result = (
                        entry.record() if entry and entry.state else failure("not_found"))
            return result

    def verify(self, op, request):
        try:
            fields = snapshot(dict(proof=lambda s: type(s) is str and len(s) == 64
                                   and ident(s[:32]) and ident(s[32:]), **SCHEMAS[op]), request)
        except (ValueError, KeyError, RuntimeError):
            return failure("invalid")
        token = fields.pop("proof")
        with self.lock:
            self.tick()
            now = self.clock()
            proof = self.proofs.get(token)
            uid = fields.get("utterance_id")
            if (not self.enabled or not proof or now >= proof.expires
                    or proof.operation != op or proof.target != uid
                    or fields["output_generation"] != self.generation or RIGHTS[op] not in self.rights):
                return failure("denied")
            entry = self.entries.get(uid)
            if not hmac.compare_digest(proof.fingerprint, self._fingerprint(op, fields)):
                return failure("id_conflict" if op == "speak" and entry else "denied")
            if proof.result is not None:
                if op == "speak" and isinstance(proof.result, dict):
                    return entry.record() if "read_own" in self.rights else failure("denied")
                return deepcopy(proof.result)
            proof.result = self._apply(op, entry, fields, now)
            return deepcopy(proof.result)

    def _apply(self, op, e, values, now):
        if op == "capabilities":
            return self.capabilities()
        if op == "unmute":
            if values["expected_policy_revision"] != self.policy:
                return failure("stale")
            if (self.blocked or self.inventory.locked or not self.inventory.usable
                    or self.policy >= MAX_REV - 1 or self.uncertain):
                return failure("blocked")
            if self.muted:
                self.policy += 1
                self.muted = False
            return self.switch()
        if not e:
            return failure("not_found")
        if op in ("cancel", "status"):
            return e.record() if e.state else failure("not_found")
        if e.state:
            return e.record() if "read_own" in self.rights else failure("denied")
        if e.refusal is not None:
            return e.refusal
        self.pending = None
        error = self.conditions(e, now)
        if error or self.slot or self.uncertain:
            e.refusal = failure(error or ("blocked" if self.uncertain else "busy"))
            return e.refusal
        return self.accept(e, values["text"], now)

    def capabilities(self):
        p = self.inventory
        flags = (("quarantined", self.quarantined), ("stopping", self.stop == "pending"),
                 ("locked", p.locked), ("unavailable", not p.usable), ("no_voice", not p.voices),
                 ("no_device", not p.devices), ("muted", self.muted), ("busy", self.slot),
                 ("full", len(self.entries) >= 1024), ("ready", True))
        static = dict(id="ntk.speech.output", version="1", operations=list(RIGHTS),
                      engine=self.engine.name, locale="ja-JP", format="plain", controls=[],
                      observations=list(p.observations), max_text_bytes=512, concurrency=1, queue=0)
        current = dict(**self.switch(), availability=next(k for k, flag in flags if flag),
                       inventory_revision=p.inventory_revision,
                       voices=list(map(asdict, p.voices)), devices=list(map(asdict, p.devices)))
        return dict(static=static, current=current)

    def clear(self):
        self.entries.clear()
        self.events.clear()
        self.ids.clear()
        self.proofs.clear()
        self.display = self.pending = None
        self.display_revision = 0
        self.secret = secrets.token_bytes(32)
        self.generation = fresh({self.generation})
        self.policy = 1
        self.muted = True
        self.uncertain = False
        self.stop = "none"

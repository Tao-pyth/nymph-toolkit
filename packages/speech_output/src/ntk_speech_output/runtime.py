"""LOCAL 用の起動スコープ、出力サービス、画面操作を模擬するホスト。"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import asyncio
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace

from nymph_toolkit.contracts import (LinkFailure, NoticeKind, OperatingState, OperationFailure,
                                     OutcomeUnknown, Placement, TemporaryUnavailable, Usage)

from ._authority import Authority, Display, failure
from .contract import CONTRACT, MS, RIGHTS, Engine, Probe, revision, valid_probe

_register = ContextVar("speech_registration", default=None)


@dataclass(frozen=True)
class Plan:
    requester: str
    output: str
    requester_sha256: str
    output_sha256: str
    configuration_sha256: str
    placements: tuple[Placement, Placement] = (Placement.LOCAL, Placement.LOCAL)


@dataclass(frozen=True)
class Safety:
    worker_gone: bool
    stream_gone: bool
    endpoint_idle: bool
    resources_reclaimed: bool

    def confirmed(self):
        return all(value is True for value in vars(self).values())


@dataclass(frozen=True)
class Unconfirmed:
    request_id: str | None = None


class Requester:
    def __init__(self, context, destination, generation, uncertain):
        self._core = context.core
        self._destination = destination
        self._generation = generation
        self._uncertain = uncertain
        self._link = None
        self._pending = {}

    @property
    def generation(self):
        return self._generation()

    async def connect(self):
        if self._link is not None:
            raise RuntimeError("speech.already_connected")
        await self._core.bind(CONTRACT.key, self._destination, timeout=1.0)
        self._link = await self._core.prepare(CONTRACT.key, timeout=1.0)

    async def send(self, op, request):
        if type(request) is not dict:
            return (request if isinstance(request, (OperationFailure, TemporaryUnavailable))
                    else failure("invalid"))
        if request.get("output_generation") != self.generation:
            return failure("stale_generation")
        if self._link is None:
            return failure("blocked")
        try:
            result = await self._link.acall(op, request, timeout=1.0)
            if not isinstance(result, LinkFailure):
                if op == "capabilities" and isinstance(result, dict):
                    self._uncertain(False, request)
                return result
        except OutcomeUnknown as exc:
            self._pending[exc.request_id] = self._link
            self._lost(op)
            return Unconfirmed(exc.request_id)
        except asyncio.CancelledError:
            self._lost(op)
            raise
        except Exception:
            pass
        self._lost(op)
        return Unconfirmed()

    def _lost(self, op):
        if op in ("mute", "unmute"):
            self._uncertain(True, None)

    def collect(self, request_id):
        link = self._pending[request_id]
        try:
            value = link.result(request_id)
        except OutcomeUnknown:
            return Unconfirmed(request_id)
        except Exception:
            value = Unconfirmed()
        link.release(request_id)
        del self._pending[request_id]
        return value

    async def close(self):
        if self._link:
            await self._link.close()
            self._link = None
            self._pending.clear()


class Output:
    def __init__(self, context, gate):
        self._gate = gate
        self._core = context.core
        self._watcher = None
        self._sleep = asyncio.sleep
        self.started = False
        self.interrupted = False
        self.closed = False
        self.released = False
        context.provide(CONTRACT.key, {op: self._handler(op) for op in RIGHTS})

    def _handler(self, op):
        async def handle(request):
            return self._gate.verify(op, request)
        return handle

    async def start(self):
        gate = self._gate
        probe = await gate.engine.probe()
        with gate.lock:
            gate.update_inventory(probe)
        # ミュート中も照会・停止を受け付ける。Core の通信枠と発話の単一枠は別。
        usage = Usage(OperatingState.RUNNING, True, 0, 8)
        await self._core.publish_usage(usage, contracts={CONTRACT.key: usage})
        self._watcher = asyncio.create_task(self._watch())
        self.started = True

    async def _watch(self):
        while True:
            await self._sleep(.025)
            self._gate.tick()

    async def run(self):
        while True:
            try:
                notice = await self._core.next_notice(timeout=1.0)
            except TimeoutError:
                continue
            if notice and notice.kind in (NoticeKind.INVALIDATED, NoticeKind.INTERRUPT,
                                          NoticeKind.SHUTDOWN):
                self.disable("shutdown" if notice.kind == NoticeKind.SHUTDOWN else "interrupted")
                if notice.kind == NoticeKind.INTERRUPT:
                    await self._core.acknowledge_interruption(notice.notice_id, timeout=1.0)
                if notice.kind == NoticeKind.SHUTDOWN:
                    return

    def disable(self, reason):
        g = self._gate
        with g.lock:
            self.interrupted = True
            g.enabled = False
            g.invalidate(reason, g.clock())
            g.display = None

    async def stop(self):
        if self.closed:
            return self.released
        self.closed = True
        g = self._gate
        with g.lock:
            # close 中の released で枠が空になっても、終了時に走っていた対象の
            # 静止が未確認なら回収成功として返さない。
            active = g.slot.entry if g.slot else None
            needs_idle = (active is not None and active.committed is not None
                          and active.finished is None)
            self.disable("shutdown")
        try:
            async with asyncio.timeout(1):
                result = await g.engine.close(g.clock() + 1000 * MS)
            with g.lock:
                self.released = (result == "released" and g.slot is None
                                 and (not needs_idle or active.stop == "confirmed"))
        except Exception:
            self.released = False
        finally:
            if self._watcher:
                self._watcher.cancel()
                await asyncio.gather(self._watcher, return_exceptions=True)
            with g.lock:
                if not self.released:
                    g._isolate()
                g.clear()
                g.slot = None
                g.owner = None
        if not self.released:
            raise RuntimeError("speech.cleanup_unconfirmed")
        return True


def register_requester(context):
    return _join("requester", context)


def output_factory(context, config):
    return _join("output", context)


def _join(role, context):
    register = _register.get()
    if register is None:
        raise PermissionError("speech.denied")
    return register(role, context)


class Host:
    """信頼済み UI だけが保持。Plan はホストが検証した実行計画の要約。"""

    def __init__(self, approved: Plan, engine: Engine, clock=time.monotonic_ns):
        self._approved = approved
        self._gate = Authority(engine, clock)
        self._roles = {}
        self._sealed = self._entered = False
        self._output = None
        self._admin = False
        self._recovering = False

    @contextmanager
    def startup(self):
        if self._entered:
            raise PermissionError("speech.denied")
        self._entered = True
        # ContextVar は登録先を運ぶだけ。署名や発行権を与えるものではない。
        token = _register.set(self._join)
        try:
            yield
        except BaseException:
            if self._output:
                self._output.disable("shutdown")
            raise
        finally:
            self._sealed = True
            _register.reset(token)

    def _join(self, role, context):
        if self._sealed:
            raise PermissionError("speech.denied")
        if (role in self._roles or context.module_id != getattr(self._approved, role)
                or not context.generation or context.settings.max_frame_bytes < 65536
                or context.settings.max_requests < 8):
            self._sealed = True
            raise PermissionError("speech.denied")
        self._roles[role] = context.module_id, context.generation
        if role == "requester":
            return Requester(context, self._approved.output, lambda: self.generation, self._uncertain)
        self._output = Output(context, self._gate)
        return self._output

    def seal(self, actual: Plan, session, rights, until_ns, *, trusted_only, safety: Safety,
             local_admin=False):
        if self._sealed:
            raise PermissionError("speech.denied")
        self._sealed = True
        g = self._gate
        if (actual != self._approved or actual.requester == actual.output
                or actual.placements != (Placement.LOCAL, Placement.LOCAL)
                or not all(re.fullmatch("[a-f0-9]{64}", s) for s in (
                    actual.configuration_sha256, actual.requester_sha256, actual.output_sha256))
                or trusted_only is not True or not session or self._roles.keys() != {"requester", "output"}
                or not self._output.started or self._output.interrupted or until_ns <= g.clock()
                or not safety.confirmed()):
            raise PermissionError("speech.denied")
        with g.lock:
            g.owner = (session, self._roles["requester"], self._roles["output"])
            g.rights, g.session_until = frozenset(rights), until_ns
            self._admin = local_admin is True
            g.enabled = True

    @property
    def generation(self):
        return self._gate.generation

    def _uncertain(self, value, request):
        g = self._gate
        with g.lock:
            if value:
                g.uncertain = True
                g.invalidate("muted", g.clock())
                g.proofs.clear()
            elif request.get("proof") in g.proofs:
                g.uncertain = False

    def present(self, display: Display):
        g = self._gate
        with g.lock:
            if not g.enabled:
                raise PermissionError("speech.denied")
            if display == g.display:
                return
            if not revision(display.revision) or display.revision <= g.display_revision:
                raise ValueError("speech.stale")
            if g.display:
                g.invalidate("display_changed", g.clock(), mute=False)
            g.display, g.display_revision = display, display.revision

    def protect(self, cause):
        if cause not in ("source_invalid", "revoked", "locked", "suspended",
                         "interrupted", "shutdown", "device_lost", "voice_missing"):
            raise ValueError("speech.invalid")
        g = self._gate
        with g.lock:
            g.invalidate(cause, g.clock())
            if cause == "locked":
                g.inventory = replace(g.inventory, locked=True)
            if cause in ("suspended", "device_lost", "voice_missing"):
                g.inventory = replace(g.inventory, usable=False, voices=(), devices=())
            g.display = None
            if cause in ("interrupted", "shutdown"):
                g.enabled = False

    def permissions(self, rights):
        g = self._gate
        with g.lock:
            updated = frozenset(rights)
            if g.rights != updated:
                g.rights = updated
                g.invalidate("revoked", g.clock())
                g.proofs.clear()

    def select(self, generation, event_id, voice_id, device_id):
        return self._gate.select(generation, event_id, voice_id, device_id)

    def issue(self, operation, generation, **fields):
        return self._gate.issue(operation, generation, fields)

    def observe(self, probe: Probe):
        g = self._gate
        with g.lock:
            g.update_inventory(probe)

    def poll(self):
        self._gate.tick()

    def rotate(self, safety: Safety, inventory: Probe, *, discard_history):
        g = self._gate
        with g.lock:
            g.tick()
            if (discard_history is not True or not g.enabled
                    or not {"silence", "enable"} <= g.rights):
                return False
            g.invalidate("muted", g.clock())
            if (g.slot or g.blocked or g.uncertain or not safety.confirmed()
                    or not self._fresh_inventory(inventory)):
                return False
            g.clear()
            g.inventory = inventory
            return True

    def _fresh_inventory(self, new):
        old = self._gate.inventory
        return (valid_probe(new) and new.usable and not new.locked
                and not {i.id for i in old.devices + old.voices}.intersection(
                    i.id for i in new.devices + new.voices))

    async def recover(self, safety: Safety, replacement: Engine):
        g = self._gate
        with g.lock:
            g.tick()
            if (not g.enabled or not self._admin or not g.quarantined or not safety.confirmed()
                    or self._recovering or g.engine is replacement):
                return False
            # probe 中は排他を解くため、復旧の所有権だけを先に予約する。
            # 後着側は同じ候補を渡されても、照会も解放もしない。
            self._recovering = True
        try:
            return await self._replace(replacement)
        finally:
            with g.lock:
                self._recovering = False

    async def _replace(self, replacement):
        g = self._gate
        try:
            async with asyncio.timeout(1):
                probe = await replacement.probe()
            with g.lock:
                g.tick()
                if (g.enabled and g.quarantined and self._fresh_inventory(probe)
                        and probe.inventory_revision > g.inventory.inventory_revision):
                    g.engine, g.inventory = replacement, probe
                    g.slot = None
                    g.stop, g.quarantined = "none", False
                    g.invalidate("muted", g.clock())
                    g.proofs.clear()
                    return True
        except Exception:
            pass
        finally:
            with g.lock:
                adopted = g.engine is replacement
            if not adopted:
                await self._discard(replacement)
        return False

    async def _discard(self, replacement):
        g = self._gate
        try:
            async with asyncio.timeout(1):
                if await replacement.close(g.clock() + 1000 * MS) != "released":
                    raise RuntimeError("speech.cleanup_unconfirmed")
        except Exception:
            # 失敗した新 worker も次回の安全確認対象になる。
            raise RuntimeError("speech.cleanup_unconfirmed") from None

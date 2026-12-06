"""Explicit operator commands for one locally launched Runtime."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from copy import deepcopy
from functools import partial
from importlib import import_module
from uuid import uuid4

from nymph_toolkit.contracts import (
    ActivityKey, ActivityState, ActivityStateError, ModuleKind, RuntimeFailure, RuntimeState, RuntimeStateError,
    UnknownActivityError,
)
from nymph_toolkit.contracts.diagnostics import CredentialField, DecimalIdField
from nymph_toolkit.core import HybridGroup, Runtime

from ._session import DiagnosticSession

_LIFECYCLE = ("start_runtime", "stop_runtime", "restart_runtime")


def _adapter_management(group):
    result = {}
    for module_id, service in group.modules.items():
        if service.spec.kind != ModuleKind.ADAPTER:
            continue
        module, attribute = service.factory.split(":")
        provider = getattr(getattr(import_module(module), attribute), "management_fields", None)
        if provider is None:
            continue
        fields = provider(deepcopy(service.config))
        if (type(fields) is not tuple or len(fields) > 16
                or any(type(field) not in (CredentialField, DecimalIdField) for field in fields)
                or len({field.id for field in fields}) != len(fields)):
            raise ValueError("Invalid adapter management declaration")
        result[module_id] = {
            field.id: {"label": field.label, "file": str(field.file), "key": field.key,
                       "kind": "credential" if isinstance(field, CredentialField) else "decimal-id"}
            for field in fields
        }
    return result


class BrowserLauncher:
    """Own at most one running HybridGroup and expose scoped local controls."""

    def __init__(self, group, *, owner_id, slots=None, queries=None, restart_factory=None, reconnectable=False):
        self._owner = owner_id
        self._validate_group(group)
        if restart_factory is not None and not callable(restart_factory):
            raise TypeError("restart_factory must be callable")
        self._factory = restart_factory
        self._manager = group.activities
        self._management = _adapter_management(group)
        self._job = self._error = None
        self._closing = False
        self._resident_owner = None
        self.runtime = Runtime(group)
        self.diagnostics = DiagnosticSession(
            group, self.runtime, slots=slots, queries=queries, reconnectable=reconnectable,
        )
        self.diagnostics._launcher = self

    def _validate_group(self, group):
        if (not isinstance(group, HybridGroup) or type(self._owner) is not str
                or self._owner not in group.modules or group.activities is None):
            raise ValueError("Configure an activity manager and a registered activity owner before the launcher")

    async def open(self, *, port=0):
        """Serve on loopback before Runtime start. Zero requests an available port."""
        return await self.diagnostics.start(port=port)

    async def stop_delivery(self):
        """Release the diagnostic child without changing the owned Runtime."""
        await self.diagnostics.stop_delivery()

    def _busy(self):
        return self._job is not None and not self._job.done()

    def _lifecycle_status(self):
        return {"busy": self._busy(), "restart": self._factory is not None, "error": self._error}

    async def _start_owned_runtime(self):
        if self._resident_owner is None:
            await self.runtime.start()
        else:
            await self._resident_owner._start_runtime(self.runtime, self.diagnostics.run_id)

    async def _stop_owned_runtime(self):
        try:
            await self.runtime.stop()
        finally:
            if self._resident_owner is not None:
                await self._resident_owner._wait_runtime(self.runtime)

    async def _transition(self, operation):
        try:
            if operation != "start_runtime":
                await self._stop_owned_runtime()
            if operation == "stop_runtime" or self._closing:
                return
            if operation == "restart_runtime":
                run_id = uuid4().hex
                try:
                    settings = partial(self.diagnostics._report_settings, run_id=run_id)
                    group = self._factory(settings)
                    self._validate_group(group)
                    runtime = Runtime(group)
                    management = _adapter_management(group)
                    self.diagnostics._replace_runtime(group, runtime, run_id)
                except Exception:
                    self._error = "restart_setup"
                    return
                self.runtime, self._manager, self._management = runtime, group.activities, management
            await self._start_owned_runtime()
        except (RuntimeFailure, RuntimeStateError):
            self._error = "runtime_failure"

    def _request_transition(self, operation):
        state = self.runtime.state
        allowed = {
            "start_runtime": state == RuntimeState.NEW,
            "stop_runtime": state == RuntimeState.RUNNING,
            "restart_runtime": self._factory is not None and state in (RuntimeState.RUNNING, RuntimeState.STOPPED),
        }
        if self._busy() or not allowed[operation]:
            return {"status": "not_available"}
        self._error = None
        self._job = asyncio.create_task(self._transition(operation), name="ntk-browser-runtime-transition")
        return {"status": "accepted"}

    def _command(self, operation, arguments):
        if self._closing or self.diagnostics.url is None:
            return {"status": "not_available"}
        if type(operation) is not str or type(arguments) is not dict or type(arguments.get("run_id")) is not str:
            return {"status": "invalid"}
        if arguments["run_id"] != self.diagnostics.run_id:
            return {"status": "conflict"}
        if operation in _LIFECYCLE:
            return self._request_transition(operation) if arguments.keys() == {"run_id"} else {"status": "invalid"}
        if (operation not in ("pause", "resume", "finish")
                or arguments.keys() != {"run_id", "activity_id", "expected_revision"}):
            return {"status": "invalid"}
        revision = arguments["expected_revision"]
        if (type(arguments["activity_id"]) is not str or type(revision) is not int
                or not 0 <= revision <= 2**53 - 1):
            return {"status": "invalid"}
        if self._busy() or self.runtime.state != RuntimeState.RUNNING:
            return {"status": "not_available"}
        try:
            key = ActivityKey(self._owner, arguments["activity_id"])
            snapshot = self._manager.snapshot(key)
        except ValueError:
            return {"status": "invalid"}
        except UnknownActivityError:
            return {"status": "not_available"}
        if snapshot.revision != revision:
            return {"status": "conflict"}
        try:
            if operation == "finish":
                if snapshot.state.terminal or snapshot.state == ActivityState.FINISHING:
                    return {"status": "not_available"}
                self._manager.request_finish(key)
                return {"status": "accepted"}
            request = self._manager.request_pause if operation == "pause" else self._manager.request_resume
            result = request(key, command_id=uuid4().hex, expected_revision=revision)
            return {"status": result.status.value}
        except ActivityStateError:
            return {"status": "not_available"}

    async def close(self):
        """Stop the owned Runtime cooperatively, then collect the diagnostic process."""
        self._closing = True
        try:
            if self._job is not None or self.runtime.state != RuntimeState.NEW:
                await self._stop_owned_runtime()
        finally:
            try:
                if self._job is not None:
                    await self._job
            finally:
                await self.diagnostics.close()

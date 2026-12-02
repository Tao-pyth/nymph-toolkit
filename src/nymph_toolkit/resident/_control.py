"""Exchange explicit commands within one user-owned profile and owner generation."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from uuid import uuid4

from ._journal import RunJournal
from ._lease import ResidentBusy, acquire_lease

_LIMIT = 32768
_SHARING_DELAYS = (.005, .010, .020, .040, .080)


def _active_process(pid):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE only
    if not handle:
        return False
    try:
        return kernel.WaitForSingleObject(handle, 0) == 258  # WAIT_TIMEOUT
    finally:
        kernel.CloseHandle(handle)


def _read(path):
    def read_json():
        try:
            with path.open("rb") as source:
                encoded = source.read(_LIMIT + 1)
            if len(encoded) > _LIMIT:
                return None
            value = json.loads(encoded)
        except (FileNotFoundError, ValueError):
            return None
        return value if type(value) is dict else None

    return _retry_sharing_conflict(read_json)


def _retry_sharing_conflict(action, *args, **kwargs):
    # Windows may briefly deny opening, replacing, or deleting a shared file.
    for delay in _SHARING_DELAYS:
        try:
            return action(*args, **kwargs)
        except PermissionError as error:
            if os.name != "nt" or error.winerror not in (5, 32):
                raise
            sleep(delay)
    return action(*args, **kwargs)


def _write(path, value):
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            json.dump(value, file, ensure_ascii=False, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        _retry_sharing_conflict(temporary.replace, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class Control:
    def __init__(self, directory):
        self.directory = directory

    def _owned(self):
        path = self.directory / "owner.lock"
        if not path.exists():
            return False
        try:
            handle = acquire_lease(path)
        except ResidentBusy:
            return True
        handle.close()
        return False

    def _owner(self):
        if not self._owned():
            return False, None
        owner = _read(self.directory / "owner.json")
        if (owner is None or set(owner) != {"generation", "delivery", "url", "pid"}
                or type(owner["pid"]) is not int or not 0 < owner["pid"] <= 2**32 - 1
                or type(owner["generation"]) is not str or owner["delivery"] not in (
                    "available", "stopped", "disconnected",
                ) or (owner["url"] is not None and type(owner["url"]) is not str)
                or not _active_process(owner["pid"])):
            return True, None
        return True, owner

    def status(self):
        owned, owner = self._owner()
        run = RunJournal(self.directory / "runs.db").latest()
        if not owned and run is not None and run["status"] in ("starting", "running"):
            run["status"] = "unconfirmed"
        delivery = "stopped" if owner is None else owner["delivery"]
        url = None if owner is None else owner["url"]
        return {"owned": owned, "run": run, "delivery": delivery, "url": url}

    def announce(self, generation, observed):
        payload = {
            "generation": generation, "pid": os.getpid(), "delivery": observed["delivery"], "url": observed["url"],
        }
        _write(self.directory / "owner.json", payload)

    def withdraw(self, generation):
        path = self.directory / "owner.json"
        owner = _read(path)
        if owner is not None and owner.get("generation") == generation:
            _retry_sharing_conflict(path.unlink, missing_ok=True)

    def request(self, action, *, enabled=None):
        if action not in ("diagnostics", "stop") or (action == "diagnostics" and type(enabled) is not bool):
            raise ValueError("Invalid resident control request")
        _, owner = self._owner()
        if owner is None:
            raise RuntimeError("A resident owner has not announced its generation")
        payload = {"generation": owner["generation"], "request_id": uuid4().hex}
        if action == "diagnostics":
            payload["enabled"] = enabled
        _write(self.directory / (action + ".json"), payload)
        return {"status": "accepted", "request_id": payload["request_id"]}

    def command(self, action, generation):
        payload = _read(self.directory / (action + ".json"))
        if payload is not None and payload.get("generation") == generation and type(payload.get("request_id")) is str:
            return payload
        return None

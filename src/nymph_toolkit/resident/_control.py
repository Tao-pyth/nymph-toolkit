"""Exchange explicit commands within one user-owned profile and owner generation."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from uuid import uuid4

from ._journal import RunJournal

_LIMIT = 32768
_SHARING_DELAYS = (.005, .010, .020, .040, .080)

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    _GENERIC_READ = 0x80000000
    _FILE_SHARE_READ_WRITE = 0x1 | 0x2
    _OPEN_EXISTING = 3
    _FILE_ATTRIBUTE_NORMAL = 0x80
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateFileW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    )
    _kernel32.CreateFileW.restype = wintypes.HANDLE
    _kernel32.ReadFile.argtypes = (
        wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID,
    )
    _kernel32.ReadFile.restype = wintypes.BOOL
    _ERROR_LOCK_VIOLATION = 33
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _kernel32.CloseHandle.restype = wintypes.BOOL

    def _open_control_fd(path, flags):
        # The CRT maps a sharing violation to EACCES and drops its WinError.
        # Preserve the OS code while retaining the CRT's read/write sharing mode.
        handle = _kernel32.CreateFileW(path, _GENERIC_READ, _FILE_SHARE_READ_WRITE,
                                       None, _OPEN_EXISTING, _FILE_ATTRIBUTE_NORMAL, None)
        if handle == wintypes.HANDLE(-1).value:
            error = ctypes.WinError(ctypes.get_last_error())
            error.filename = path
            raise error
        try:
            return msvcrt.open_osfhandle(handle, flags)
        except BaseException:
            # Ownership transfers to the file descriptor only on success.
            _kernel32.CloseHandle(handle)
            raise
else:
    _open_control_fd = None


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
            with open(path, "rb", opener=_open_control_fd) as source:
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
        try:
            source = path.open("rb", buffering=0)
        except FileNotFoundError:
            return False
        with source:
            if os.name != "nt":
                raise OSError("Resident Runtime ownership requires Windows")
            # Taking the lease even briefly can reject a concurrent start. Probe
            # the same byte without locking it. ReadFile preserves the distinction
            # between a byte-range lock and an unrelated access denial.
            handle = msvcrt.get_osfhandle(source.fileno())
            byte = ctypes.c_char()
            count = wintypes.DWORD()
            if _kernel32.ReadFile(handle, ctypes.byref(byte), 1, ctypes.byref(count), None):
                return False  # Includes EOF on an empty, unlocked file.
            error = ctypes.get_last_error()
            if error == _ERROR_LOCK_VIOLATION:
                return True
            raise ctypes.WinError(error)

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

"""Windows 11 backend. No titles, input hooks, screenshots or process enumeration."""

# SPDX-License-Identifier: Apache-2.0
import ctypes as c
from ctypes import wintypes as w
import os
import platform
from queue import Empty, Full, Queue
import sys
import threading

if sys.platform == "win32" and c.sizeof(c.c_void_p) == 8:
    user = c.WinDLL("user32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    wts = c.WinDLL("wtsapi32", use_last_error=True)
    WindowProc = c.WINFUNCTYPE(c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    WinEvent = c.WINFUNCTYPE(None, w.HANDLE, w.DWORD, w.HWND, w.LONG, w.LONG, w.DWORD, w.DWORD)
    EnumProc = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def signature(function, result, *arguments):
        function.argtypes = arguments
        function.restype = result

    signature(user.GetForegroundWindow, w.HWND)
    signature(user.GetWindowThreadProcessId, w.DWORD, w.HWND, c.POINTER(w.DWORD))
    signature(user.EnumWindows, w.BOOL, EnumProc, w.LPARAM)
    signature(user.IsWindowVisible, w.BOOL, w.HWND)
    signature(user.GetClassNameW, c.c_int, w.HWND, w.LPWSTR, c.c_int)
    signature(kernel.OpenProcess, w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
    signature(kernel.QueryFullProcessImageNameW, w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD))
    signature(kernel.CloseHandle, w.BOOL, w.HANDLE)
    signature(wts.WTSQuerySessionInformationW, w.BOOL, w.HANDLE, w.DWORD, c.c_int,
              c.POINTER(c.c_void_p), c.POINTER(w.DWORD))
    signature(wts.WTSFreeMemory, None, c.c_void_p)
    signature(wts.WTSRegisterSessionNotification, w.BOOL, w.HWND, w.DWORD)
    signature(wts.WTSUnRegisterSessionNotification, w.BOOL, w.HWND)
    signature(user.CreateWindowExW, w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
              c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, c.c_void_p)
    signature(user.SetWindowLongPtrW, c.c_void_p, w.HWND, c.c_int, WindowProc)
    signature(user.DefWindowProcW, c.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
    signature(user.DestroyWindow, w.BOOL, w.HWND)
    signature(user.SetWinEventHook, w.HANDLE, w.DWORD, w.DWORD, w.HMODULE, WinEvent,
              w.DWORD, w.DWORD, w.DWORD)
    signature(user.UnhookWinEvent, w.BOOL, w.HANDLE)
    signature(user.GetMessageW, c.c_int, c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT)
    signature(user.DispatchMessageW, c.c_ssize_t, c.POINTER(w.MSG))
    signature(user.PostMessageW, w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


def supported():
    if sys.platform != "win32" or c.sizeof(c.c_void_p) != 8:
        return False
    version = sys.getwindowsversion()
    return (version.product_type == 1 and version.build >= 22000
            and platform.machine().lower() in ("amd64", "x86_64"))


def elevated():
    return bool(c.WinDLL("shell32").IsUserAnAdmin())


def unlocked():
    # WTSSessionInfoEx, level 1. The union is 8-byte aligned on x64.
    data = c.c_void_p()
    size = w.DWORD()
    if not wts.WTSQuerySessionInformationW(None, 0xffffffff, 25, c.byref(data), c.byref(size)):
        return False
    try:
        if not data.value or size.value < 20 or w.DWORD.from_address(data.value).value != 1:
            return False
        state = w.DWORD.from_address(data.value + 12).value
        flags = w.DWORD.from_address(data.value + 16).value
        return state == 0 and flags == 1  # WTSActive and WTS_SESSIONSTATE_UNLOCK
    finally:
        wts.WTSFreeMemory(data)


def failure():
    return {5: "os_access_denied", 1400: "target_gone"}.get(c.get_last_error(), "unavailable")


def identify(hwnd, allowed):
    """Return only an authorized app ID. Never trust an out parameter on failure."""
    pid = w.DWORD()
    thread = user.GetWindowThreadProcessId(hwnd, c.byref(pid))
    if not thread:
        return failure(), None
    handle = kernel.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return failure(), None
    try:
        size = w.DWORD(32768)
        path = c.create_unicode_buffer(size.value)
        if not kernel.QueryFullProcessImageNameW(handle, 0, path, c.byref(size)):
            return failure(), None
        app = allowed.get(os.path.normcase(path.value))
        if app is None:
            return "out_of_scope", None
        if os.path.basename(path.value).lower() == "explorer.exe":
            name = c.create_unicode_buffer(256)
            if not user.GetClassNameW(hwnd, name, len(name)):
                return failure(), None
            if name.value not in {"CabinetWClass", "ExploreWClass"}:
                return "out_of_scope", None
        confirmed = w.DWORD()
        if user.GetWindowThreadProcessId(hwnd, c.byref(confirmed)) != thread or confirmed.value != pid.value:
            return "target_gone", None
        return "observed", (app, pid.value, thread, hwnd)
    finally:
        kernel.CloseHandle(handle)


def foreground(allowed):
    hwnd = user.GetForegroundWindow()
    if not hwnd:
        return "unavailable", None
    status, key = identify(hwnd, allowed)
    if user.GetForegroundWindow() != hwnd:
        return "unavailable", None
    return status, key


def presence(allowed):
    found = set()
    incomplete = None

    @EnumProc
    def visit(hwnd, unused):
        nonlocal incomplete
        try:
            if user.IsWindowVisible(hwnd):
                status, key = identify(hwnd, allowed)
                if key:
                    found.add(key[0])
                elif status != "out_of_scope":
                    incomplete = status
        except Exception:
            incomplete = "unavailable"
        return True

    if not user.EnumWindows(visit, 0):
        incomplete = "unavailable"
    return {app: ("observed", True) if app in found else
            (incomplete, None) if incomplete else ("observed", False) for app in allowed.values()}


class Notifications:
    """Own all HWND and hook lifetimes on one thread. Events only invalidate snapshots."""

    def __init__(self, watch_foreground):
        self.watch_foreground = watch_foreground
        self.queue = Queue(maxsize=256)
        self.overflow = threading.Event()
        self.ready = threading.Event()
        self.window = None
        self.failed = False
        self.thread = threading.Thread(target=self._pump, name="ntk-desktop-events")

    def start(self):
        self.thread.start()
        self.ready.wait()
        if self.failed:
            self.thread.join()
            raise OSError("Desktop notifications unavailable")

    def stop(self):
        if self.thread.is_alive() and self.window:
            if not user.PostMessageW(self.window, 0x8011, 0, 0) and self.thread.is_alive():
                raise OSError("Cannot stop Desktop notification loop")
        self.thread.join(2)
        if self.thread.is_alive() or self.failed:
            raise OSError("Desktop notification loop failed")

    def _notify(self, value):
        try:
            self.queue.put_nowait(value)
        except Full:
            self.overflow.set()

    def drain(self):
        changed = set()
        for _ in range(256):
            try:
                changed.add(self.queue.get_nowait())
            except Empty:
                break
        if self.overflow.is_set():
            self.overflow.clear()
            changed.add("gap")
        return changed

    def _pump(self):
        @WinEvent
        def on_foreground(hook, event, hwnd, obj, child, tid, tick):
            self._notify("foreground")

        @WindowProc
        def on_message(hwnd, message, param, value):
            if message == 0x0010:  # WM_CLOSE: only the owner may destroy this private window.
                return 0
            if message == 0x02B1:  # WM_WTSSESSION_CHANGE
                self._notify("session")
            elif message == 0x0218 and param in (4, 7, 18):  # suspend/resume
                self._notify("gap")
            return user.DefWindowProcW(hwnd, message, param, value)

        hook = None
        registered = False
        try:
            self.window = user.CreateWindowExW(0, "STATIC", None, 0x80000000, 0, 0, 1, 1,
                                               None, None, None, None)
            if not self.window or not user.SetWindowLongPtrW(self.window, -4, on_message):
                raise OSError("Cannot create notification window")
            registered = wts.WTSRegisterSessionNotification(self.window, 0)
            if not registered:
                raise OSError("Cannot register session notifications")
            if self.watch_foreground:
                hook = user.SetWinEventHook(3, 3, None, on_foreground, 0, 0, 0)
                if not hook:
                    raise OSError("Cannot register foreground notifications")
            self.ready.set()
            message = w.MSG()
            while True:
                if user.GetMessageW(c.byref(message), None, 0, 0) <= 0:
                    raise OSError("Unexpected end of notification loop")
                if message.message == 0x8011:
                    break
                user.DispatchMessageW(c.byref(message))
        except Exception:
            self.failed = True
        finally:
            if hook and not user.UnhookWinEvent(hook):
                self.failed = True
            if registered and not wts.WTSUnRegisterSessionNotification(self.window):
                self.failed = True
            if self.window and not user.DestroyWindow(self.window):
                self.failed = True
            self.ready.set()

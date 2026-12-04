"""Explicit registration for the current Windows user's interactive sign-in."""

# SPDX-License-Identifier: Apache-2.0
import os
from pathlib import Path
import subprocess
import sys

from ._lease import acquire_lease

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE = "Nymph Toolkit Resident"


def _command(profile):
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        raise OSError("pythonw.exe is required in the resident Python environment")
    command = subprocess.list2cmdline([str(pythonw), "-m", "nymph_toolkit.resident",
                                       "--profile", str(profile), "run", "--signin"])
    if len(command.encode("utf-16-le")) // 2 > 260:
        raise ValueError("The Windows sign-in command exceeds the 260-character Run limit")
    return command


def _read():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY) as key:
            value, kind = winreg.QueryValueEx(key, _VALUE)
    except FileNotFoundError:
        return None
    return value, kind


def _state(command):
    import winreg

    value = _read()
    if value is None:
        return "disabled"
    return "enabled" if value == (command, winreg.REG_SZ) else "other_profile"


def _lock_path():
    app_data = os.environ.get("LOCALAPPDATA")
    root = Path(app_data) if app_data else Path.home() / "AppData" / "Local"
    return root / "NymphToolkit" / "Resident" / "autostart.lock"


def registration(profile, mode):
    import winreg

    command = _command(profile)
    if mode == "status":
        return _state(command)
    if mode not in ("enable", "disable"):
        raise ValueError("Invalid sign-in registration operation")
    lock = _lock_path()
    lock.parent.mkdir(parents=True, exist_ok=True)
    with acquire_lease(lock):
        previous = _state(command)
        if previous == "other_profile":
            return previous
        if mode == "enable" and previous == "disabled":
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _KEY, access=winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, _VALUE, 0, winreg.REG_SZ, command)
            return "enabled"
        if mode == "disable" and previous == "enabled":
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY, access=winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, _VALUE)
            return "disabled"
        return previous

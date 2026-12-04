"""Windows resident control with an explicitly selected local profile."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from dataclasses import dataclass
from importlib import import_module
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from uuid import uuid4

from nymph_toolkit.contracts import RuntimeFailure
from . import ResidentBusy, ResidentHost, ResidentStartBlocked
from ._control import Control
from ._signin import registration

_FACTORY = re.compile(r"(?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*:[A-Za-z_]\w*", re.ASCII)


@dataclass(frozen=True)
class Profile:
    path: Path
    directory: Path
    factory: str
    diagnostics: bool
    port: int

    def make_launcher(self):
        module, name = self.factory.split(":")
        return getattr(import_module(module), name)()


def read_profile(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as source:
        encoded = source.read(32769)
    if len(encoded) > 32768:
        raise ValueError("The resident profile exceeds 32768 bytes")
    data = json.loads(encoded)
    required = {"state_directory", "launcher_factory"}
    if type(data) is not dict or not required <= data.keys() or data.keys() - (required | {"diagnostics", "port"}):
        raise ValueError("Profile requires state_directory and launcher_factory")
    if type(data["state_directory"]) is not str or not Path(data["state_directory"]).is_absolute():
        raise ValueError("Profile state_directory must be absolute")
    factory = data["launcher_factory"]
    diagnostics, port = data.get("diagnostics", True), data.get("port", 0)
    if type(factory) is not str or _FACTORY.fullmatch(factory) is None:
        raise ValueError("Profile launcher_factory requires an installed module:factory")
    if type(diagnostics) is not bool or type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Profile diagnostics requires a boolean and port requires 0..65535")
    return Profile(path, Path(data["state_directory"]).resolve(), factory, diagnostics, port)


def parser():
    command = argparse.ArgumentParser(description=__doc__)
    command.add_argument("--profile", required=True)
    sub = command.add_subparsers(dest="operation", required=True)
    runner = sub.add_parser("run")
    mode = runner.add_mutually_exclusive_group()
    mode.add_argument("--signin", action="store_true")
    mode.add_argument("--acknowledge")
    sub.add_parser("status")
    sub.add_parser("stop")
    sub.add_parser("diagnostics").add_argument("state", choices=("on", "off"))
    sub.add_parser("autostart").add_argument("mode", choices=("status", "enable", "disable"))
    return command


def _print(value):
    if sys.stdout is not None:
        # Keep machine output readable even when an older Windows console serializes ASCII.
        print(json.dumps(value, ensure_ascii=True, allow_nan=False), flush=True)


async def _run(profile, control, acknowledge):
    generation = uuid4().hex
    async with ResidentHost(profile.directory, profile.make_launcher) as host:
        control.announce(generation, host.status())
        try:
            await _serve(profile, control, host, generation, acknowledge)
        finally:
            control.withdraw(generation)
    return 0


async def _serve(profile, control, host, generation, acknowledge):
    launcher = await host.start(acknowledge=acknowledge)
    if profile.diagnostics:
        await launcher.open(port=profile.port)
    snapshot = host.status()
    control.announce(generation, snapshot)
    _print({"status": "started", **snapshot})
    previous_request = None
    while control.command("stop", generation) is None:
        request = control.command("diagnostics", generation)
        if (request is not None and request["request_id"] != previous_request
                and type(request.get("enabled")) is bool):
            previous_request = request["request_id"]
            if not request["enabled"]:
                await launcher.stop_delivery()
            elif launcher.diagnostics.url is None:
                await launcher.open(port=profile.port)
        current = host.status()
        if (current["url"], current["delivery"]) != (snapshot["url"], snapshot["delivery"]):
            control.announce(generation, current)
        snapshot = current
        await asyncio.sleep(.2)


def main(argv=None):
    args = parser().parse_args(argv)
    if os.name != "nt":
        _print({"status": "unsupported", "message": "Windows is required for resident control"})
        return 2
    try:
        profile = read_profile(args.profile)
        control = Control(profile.directory)
        if args.operation == "run":
            if args.signin and registration(profile.path, "status") != "enabled":
                _print({"status": "disabled"})
                return 4
            return asyncio.run(_run(profile, control, args.acknowledge))
        if args.operation == "autostart":
            status = registration(profile.path, args.mode)
            _print({"status": status})
            return 3 if status == "other_profile" else 0
        if args.operation == "status":
            _print(control.status())
        elif args.operation == "stop":
            _print(control.request("stop"))
        else:
            _print(control.request("diagnostics", enabled=args.state == "on"))
        return 0
    except ResidentBusy:
        _print({"status": "already_owned"})
        return 3
    except ResidentStartBlocked as error:
        _print({"status": "acknowledgment_required", "previous": error.previous})
        return 4
    except KeyboardInterrupt:
        return 0
    except (RuntimeFailure, sqlite3.Error, ImportError, AttributeError, OSError, ValueError, RuntimeError) as error:
        _print({"status": "error", "message": str(error)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

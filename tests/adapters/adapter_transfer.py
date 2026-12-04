"""Exercise a manual Calendar update, then replay its saved ZIP and lock on another runner."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from examples.custom_adapter_demo import base_group
from nymph_toolkit.adapter_packages import AdapterCatalog, plan_configuration, start_configuration
from nymph_toolkit.contracts import ContractKey

CALENDAR = Path(__file__).resolve().parents[2] / "examples" / "custom_calendar"
UPDATED_ZIP = "my-calendar-1.1.0.zip"


def _package(path, version, appointment):
    manifest = (CALENDAR / "adapter.toml").read_text(encoding="utf-8")
    member = "src/my_calendar/__init__.py"
    source = (CALENDAR / member).read_text(encoding="utf-8")
    # A different appointment makes the loaded implementation observable through
    # the public operation even if the catalog describes the expected new ZIP.
    example_entries = '["09:00"]'
    assert source.count(example_entries) == 1
    with ZipFile(path, "x") as archive:
        archive.writestr("adapter.toml", manifest.replace('version = "1.0.0"', f'version = "{version}"', 1))
        archive.writestr(member, source.replace(example_entries, json.dumps([appointment]), 1))
    return sha256(path.read_bytes()).hexdigest()


def _select(catalog, version):
    config = "schema_version = 1\n[adapters]\n"
    if version:
        config += (
            '[adapters.calendar]\npackage = "my.calendar"\nsource = "self"\n'
            f'version = "{version}"\nplacement = "local"\n'
            '[adapters.calendar.config]\ntime_zone = "UTC"\n'
        )
    (catalog.root / "ntk.toml").write_text(config, encoding="utf-8")


async def _check_calendar(active, version, digest, appointment):
    selected = active.plan.lock_payload()["adapters"]["calendar"]
    assert (selected["package"], selected["source"], selected["version"], selected["sha256"]) == (
        "my.calendar", "self", version, digest,
    )
    client = active.group.client("reader")
    key = ContractKey("my.calendar.read", "1")
    await client.bind(key, "calendar", timeout=5)
    assert await client.invoke(key, "list_schedule", timeout=5) == {"time_zone": "UTC", "entries": [appointment]}


async def _save(root, bundle):
    catalog = AdapterCatalog(root)
    catalog.refresh()
    old = _package(catalog.inbox / "my-calendar-1.0.0.zip", "1.0.0", "09:00")
    _select(catalog, "1.0.0")
    assert plan_configuration(catalog).added == ("calendar",)
    lock = root / "ntk.lock"
    async with start_configuration(catalog, lambda: base_group(root)) as active:
        before = lock.read_bytes()
        archive = catalog.inbox / UPDATED_ZIP
        new = _package(archive, "1.1.0", "10:00")
        _select(catalog, "1.1.0")
        assert plan_configuration(catalog).changed == ("calendar",)
        assert lock.read_bytes() == before
        await _check_calendar(active, "1.0.0", old, "09:00")

    async with start_configuration(catalog, lambda: base_group(root)) as updated:
        await _check_calendar(updated, "1.1.0", new, "10:00")
        assert lock.read_bytes() == updated.plan.lock_bytes()
        # Transfer only the operator's last successful lock and the selected ZIP.
        # The second machine supplies its own Core and never sees this ntk.toml.
        bundle.mkdir()
        shutil.copyfile(lock, bundle / "ntk.lock")
        shutil.copyfile(archive, bundle / UPDATED_ZIP)
        _select(catalog, None)
        assert plan_configuration(catalog).removed == ("calendar",)
        assert lock.read_bytes() == (bundle / "ntk.lock").read_bytes()
    async with start_configuration(catalog, lambda: base_group(root)) as removed:
        assert "calendar" not in removed.group.modules
        assert json.loads(lock.read_bytes())["adapters"] == {}


async def _restore(root, bundle):
    catalog = AdapterCatalog(root)
    catalog.refresh()
    saved = (bundle / "ntk.lock").read_bytes()
    (root / "ntk.lock").write_bytes(saved)
    archive = shutil.copyfile(bundle / UPDATED_ZIP, catalog.inbox / UPDATED_ZIP)
    assert not (root / "ntk.toml").exists()
    async with start_configuration(catalog, lambda: base_group(root), last_successful=True) as restored:
        assert restored.plan.lock_bytes() == saved
        await _check_calendar(restored, "1.1.0", sha256(archive.read_bytes()).hexdigest(), "10:00")
    assert (root / "ntk.lock").read_bytes() == saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("save", "restore"))
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        operation = _save if args.operation == "save" else _restore
        asyncio.run(operation(Path(directory).resolve(), args.bundle.resolve()))
    for filename in ("ntk.lock", UPDATED_ZIP):
        print(sys.platform, sys.version.split()[0], args.operation, filename,
              sha256((args.bundle / filename).read_bytes()).hexdigest())

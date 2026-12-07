"""Run an author-supplied Calendar ZIP alongside the official Document ZIP."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from datetime import timedelta
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from nymph_toolkit.adapter_packages import start_configuration
from nymph_toolkit.contracts import ContractKey, HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, Placement
from nymph_toolkit.contracts.document import DOCUMENT_KEY
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT
from nymph_toolkit.core import FileStore, HybridGroup


def base_group(root):
    """Return a fresh group with temporary Memory storage and a local requester."""
    store = FileStore(root / "core", root / "archive", retention=timedelta(days=1), batch_size=16, flush_interval=.05)
    group = HybridGroup(HybridSettings(10, 3, 30, 65536, 32, 4), store)
    group.register_module(
        ModuleSpec("memory", ModuleKind.SUBSYSTEM), ModuleAdvertisement("memory", "1", (MEMORY_CONTRACT,)),
        "nymph_toolkit.subsystems.memory:factory", {"path": str(root / "memory.db")}, Placement.LOCAL,
    )
    group.register_module(
        ModuleSpec("reader", ModuleKind.SUBSYSTEM), ModuleAdvertisement("reader", "1", ()),
        "examples.interaction_setup:requester_factory", {}, Placement.LOCAL,
    )
    return group


async def exercise(root, document_zip):
    """Read a schedule and import a synthetic document using a fresh configuration root."""
    from examples.adapter_zip_setup import prepare_document

    # Explicit refresh admits the supplied Document archive. The Calendar ZIP
    # is then added to the inbox and discovered by the normal startup refresh.
    catalog = prepare_document(root, document_zip, Placement.LOCAL)
    source = Path(__file__).resolve().with_name("custom_calendar")
    with ZipFile(catalog.inbox / "my-calendar-1.0.0.zip", "x") as archive:
        for member in ("adapter.toml", "src/my_calendar/__init__.py"):
            archive.write(source / member, member)
    with (catalog.root / "ntk.toml").open("a", encoding="utf-8") as config:
        config.write('\n[adapters.calendar]\npackage = "my.calendar"\nsource = "self"\n'
                     'version = "1.0.0"\nplacement = "local"\n[adapters.calendar.config]\ntime_zone = "UTC"\n')

    (root / "note.md").write_text("A scheduled reading", encoding="utf-8")
    async with start_configuration(catalog, lambda: base_group(root)) as running:
        client = running.group.client("reader")
        schedule_key = ContractKey("my.calendar.read", "1")
        await client.bind(schedule_key, "calendar", timeout=5)
        schedule = await client.invoke(schedule_key, "list_schedule", timeout=5)
        assert schedule == {"time_zone": "UTC", "entries": ["09:00"]}, schedule
        await client.bind(DOCUMENT_KEY, "document", timeout=5)
        receipt = await client.invoke(DOCUMENT_KEY, "ingest", {
            "path": "note.md", "record_id": "reading", "kind": "knowledge",
            "source_kind": "reported", "occurred_at": "2026-12-01T09:00:00Z",
        }, timeout=10)
        assert receipt["content"] == "A scheduled reading", receipt
    installed, rejected = catalog.refresh()
    assert not rejected and {p.manifest.package for p in installed} == {"my.calendar", "ntk.document"}
    print("PASS: custom Calendar and official Document ZIPs, startup refresh and explicit refresh")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter-zip", type=Path, required=True, help="Official Document ZIP")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory() as directory:
        asyncio.run(exercise(Path(directory).resolve(), args.adapter_zip))

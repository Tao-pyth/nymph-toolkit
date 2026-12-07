"""Inspect and install compatible adapter ZIPs without executing their code."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from dataclasses import asdict
from importlib import import_module
import json
from pathlib import Path

from nymph_toolkit.contracts import RuntimeFailure
from . import AdapterCatalog, prepare_updates, start_configuration
from ._manifest import _FACTORY


def _package(root, item):
    manifest = item.manifest
    dependencies = {role: {"id": key.contract_id, "version": key.version}
                    for role, key in manifest.dependencies}
    for role, key in manifest.additional_dependencies:
        dependencies[role].setdefault("also", []).append({"id": key.contract_id, "version": key.version})
    return {
        "package": manifest.package, "version": manifest.version, "source": manifest.source,
        "sha256": item.sha256, "directory": item.directory.relative_to(root).as_posix(),
        "factory": manifest.factory,
        "provides": [
            {"id": provided.contract.key.contract_id, "version": provided.contract.key.version,
             "operations": {op.name: op.mode.value for op in provided.contract.operations},
             "when": provided.when}
            for provided in manifest.provides
        ],
        "dependencies": dependencies,
        "config": {name: {"type": field.kind, "required": field.required,
                          **({"label": field.label} if field.label is not None else {})}
                   for name, field in manifest.config},
        "python_requirements": [{"name": row.name, "version": row.version, "when": row.when}
                                for row in manifest.python_requirements],
    }


async def _run(catalog, factory, last_successful):
    if _FACTORY.fullmatch(factory) is None:
        raise ValueError("The base factory requires an installed module:factory")
    module, name = factory.split(":")
    build_group = getattr(import_module(module), name)
    async with start_configuration(catalog, build_group, last_successful=last_successful) as composed:
        print(json.dumps({
            "status": "running", "modules": [row.module_id for row in composed.plan.adapters],
        }), flush=True)
        await composed.runtime.wait()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    sub = parser.add_subparsers(dest="operation", required=True)
    sub.add_parser("refresh")
    sub.add_parser("prepare-updates")
    runner = sub.add_parser("run")
    runner.add_argument("--base-factory", required=True)
    runner.add_argument("--last-successful", action="store_true")
    args = parser.parse_args(argv)
    try:
        catalog = AdapterCatalog(Path(args.root).resolve())
        if args.operation == "run":
            asyncio.run(_run(catalog, args.base_factory, args.last_successful))
            return 0
        if args.operation == "prepare-updates":
            updates = prepare_updates(catalog)
            print(json.dumps({"updates": [asdict(item) for item in updates]}, sort_keys=True))
            return 2 if any(item.status == "failed" for item in updates) else 0
        installed, rejected = catalog.refresh()
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, ImportError, AttributeError, RuntimeFailure) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps({
        "installed": [_package(catalog.root, item) for item in installed],
        "rejected": rejected,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

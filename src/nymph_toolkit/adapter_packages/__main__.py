"""Inspect and install compatible adapter ZIPs without executing their code."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from importlib.metadata import PackageNotFoundError
import json
from pathlib import Path

from . import AdapterCatalog


def _package(root, item):
    manifest = item.manifest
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
        "dependencies": {role: {"id": contract.contract_id, "version": contract.version}
                         for role, contract in manifest.dependencies},
        "config": {name: {"type": field.kind, "required": field.required} for name, field in manifest.config},
        "python_requirements": [{"name": row.name, "version": row.version, "when": row.when}
                                for row in manifest.python_requirements],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("operation", choices=("refresh",))
    args = parser.parse_args(argv)
    try:
        catalog = AdapterCatalog(Path(args.root).resolve())
        installed, rejected = catalog.refresh()
    except (OSError, ValueError, PackageNotFoundError) as error:
        print(json.dumps({"error": str(error)}))
        return 2
    print(json.dumps({
        "installed": [_package(catalog.root, item) for item in installed],
        "rejected": rejected,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

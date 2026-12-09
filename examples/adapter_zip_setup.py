"""Prepare verified official ZIPs in example-only temporary configurations."""

# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
import json
from pathlib import Path
import shutil

from nymph_toolkit.adapter_packages import AdapterCatalog


def stage_official(catalog, archive, package):
    catalog.inbox.mkdir(parents=True, exist_ok=True)
    archive = Path(archive)
    target = catalog.inbox / archive.name
    if archive.resolve() != target.resolve():
        shutil.copyfile(archive, target)
    digest = sha256(target.read_bytes()).hexdigest()
    selected = [item for item in catalog.refresh()[0]
                if (item.manifest.package, item.manifest.source, item.sha256) == (package, "official", digest)]
    if len(selected) != 1:
        raise ValueError(f"Provide the verified official {package} adapter ZIP")
    return selected[0]


def adapter_selection(module, package, placement, *, dependencies, settings, pinned=True):
    def fields(values):
        return "".join(f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in values.items())

    declaration = {
        "package": package.manifest.package, "source": package.manifest.source,
        "version": package.manifest.version, "placement": placement.value,
    }
    if pinned:
        declaration["sha256"] = package.sha256
    return (f"[adapters.{module}]\n" + fields(declaration)
            + f"[adapters.{module}.dependencies]\n" + fields(dependencies)
            + f"[adapters.{module}.config]\n" + fields(settings))


def write_configuration(catalog, *rows):
    (catalog.root / "ntk.toml").write_text("schema_version = 1\n" + "".join(rows), encoding="utf-8")


def prepare_document(root, archive, placement, *, memory="memory", pdf=False):
    catalog = AdapterCatalog(root / "composition")
    package = stage_official(catalog, archive, "ntk.document")
    write_configuration(catalog, adapter_selection(
        "document", package, placement, dependencies={"memory_module_id": memory},
        settings={"root": root.as_posix(), "enable_pdf": pdf},
    ))
    return catalog

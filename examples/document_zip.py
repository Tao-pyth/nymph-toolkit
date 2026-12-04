"""Prepare a Document ZIP in an example-only temporary configuration."""

# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import shutil

from nymph_toolkit.adapter_packages import AdapterCatalog


def prepare_document(root, archive, placement, *, memory="memory", pdf=False):
    catalog = AdapterCatalog(root / "composition")
    catalog.inbox.mkdir(parents=True, exist_ok=True)
    archive = Path(archive)
    shutil.copyfile(archive, catalog.inbox / archive.name)
    selected = catalog.refresh()[0]
    if len(selected) != 1 or (selected[0].manifest.package, selected[0].manifest.source) != ("ntk.document", "official"):
        raise ValueError("Provide the verified official Document adapter ZIP")
    package = selected[0]
    config = f"""schema_version = 1
[adapters.document]
package = "ntk.document"
source = "official"
version = "{package.manifest.version}"
sha256 = "{package.sha256}"
placement = "{placement.value}"
[adapters.document.dependencies]
memory_module_id = "{memory}"
[adapters.document.config]
root = {json.dumps(root.as_posix(), ensure_ascii=False)}
enable_pdf = {str(pdf).lower()}
"""
    (catalog.root / "ntk.toml").write_text(config, encoding="utf-8")
    return catalog

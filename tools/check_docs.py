"""Verify documentation links, formatting, license and standalone handoff."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]

# The dedicated task owns these files and links into them.
REPO_DOCS = "https://github.com/Tao-pyth/nymph-toolkit/blob/main/docs/"
CUSTOMER = {ROOT / name for name in (
    "docs/customer-guide.md", "docs/customer-guide.sources.json",
    "docs/customer-guide-authoring.md", "docs/validation/customer-guide.md",
)}


def check_markdown(*, customer=False):
    files = sorted(ROOT.glob("*.md")) + sorted((ROOT / "docs").rglob("*.md"))
    links = checked = 0
    for path in files:
        dedicated = path in CUSTOMER
        if dedicated and not customer:
            continue
        raw = path.read_bytes()
        text = raw.decode("utf-8")
        if dedicated == customer:
            checked += 1
            assert b"\r" not in raw and text.endswith("\n") and "\ufffd" not in text, path
            assert all(line == line.rstrip() for line in text.splitlines()), path
            assert len(re.findall(r"^```", text, re.M)) % 2 == 0, path
        for _, target in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", text):
            if customer and target.startswith(REPO_DOCS):
                # Guides are linked from the sdist but distributed separately.
                target = str(ROOT / "docs" / target.removeprefix(REPO_DOCS))
            elif "://" in target:
                continue
            destination, _, fragment = target.partition("#")
            resolved = Path(os.path.normpath(path.parent / unquote(destination))) if destination else path
            if (dedicated or resolved in CUSTOMER) != customer:
                continue
            links += 1
            assert resolved.is_file(), (path, target)
            if fragment:
                body = text if resolved == path else resolved.read_text(encoding="utf-8")
                assert f'id="{fragment}"' in body, (path, target)
    print(f"PASS: {checked} Markdown files, {links} local links, UTF-8/LF")


def main():
    check_markdown()
    assert hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest() == (
        "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
    )
    subprocess.run([sys.executable, str(ROOT / "tools/build_handoff.py"), "--check"], check=True)
    print("PASS: license")


if __name__ == "__main__":
    main()

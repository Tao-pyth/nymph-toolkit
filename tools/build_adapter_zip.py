"""Build a reproducible adapter ZIP from an official package source directory."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tomllib
from zipfile import ZipFile, ZipInfo

_DATA_FORMAT = {
    "document": "stateless-1", "input-candidate": "stateless-1",
    "text-interaction": "stateless-1", "web": "stateless-1",
}


def build_adapter(source: Path, out_dir: Path) -> Path:
    manifest = source / "adapter.toml"
    with manifest.open("rb") as file:
        version = tomllib.load(file)["version"]
    payload = [manifest, source / "README.md", source / "LICENSE"]
    payload.extend(
        path for path in (source / "src").rglob("*") if path.is_file()
        and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    destination = out_dir / f"ntk-{source.name}-{version}.zip"
    with ZipFile(destination, "w") as archive:
        for path in sorted(payload):
            member = ZipInfo(path.relative_to(source).as_posix(), (1980, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, path.read_bytes())
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="+", choices=tuple(_DATA_FORMAT))
    parser.add_argument("--out-dir", type=Path, default=Path("dist/adapters"))
    parser.add_argument("--index", action="store_true", help="Generate the matching public Release index")
    args = parser.parse_args()
    packages = Path(__file__).resolve().parents[1] / "packages"
    rows = []
    for name in sorted(set(args.packages)):
        path = build_adapter(packages / name, args.out_dir)
        print(path)
        if args.index:
            with ZipFile(path) as archive:
                manifest = tomllib.loads(archive.read("adapter.toml").decode("utf-8"))
            rows.append({
                "package": manifest["package"], "version": manifest["version"], "asset": path.name,
                "sha256": sha256(path.read_bytes()).hexdigest(), "ntk": manifest["compatibility"]["ntk"],
                "data_format": _DATA_FORMAT[name], "migration": False,
            })
    if args.index:
        index = args.out_dir / "ntk-adapter-index.json"
        index.write_text(json.dumps({"schema_version": 1, "packages": rows}, sort_keys=True, indent=2) + "\n",
                         encoding="utf-8", newline="\n")
        print(index)


if __name__ == "__main__":
    main()

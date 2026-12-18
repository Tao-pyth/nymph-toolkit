"""Build a reproducible adapter ZIP from an official package source directory."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from pathlib import Path
import tomllib
from zipfile import ZipFile, ZipInfo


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
    parser.add_argument("package", choices=("document", "desktop"))
    parser.add_argument("--out-dir", type=Path, default=Path("dist/adapters"))
    args = parser.parse_args()
    packages = Path(__file__).resolve().parents[1] / "packages"
    print(build_adapter(packages / args.package, args.out_dir))


if __name__ == "__main__":
    main()

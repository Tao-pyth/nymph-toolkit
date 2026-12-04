"""Run the resident provenance probe from the built Windows wheel and sdist."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from pathlib import Path
import subprocess
import sys
import tarfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()

    wheels = list(args.dist_dir.resolve().glob("*.whl"))
    sdists = list(args.dist_dir.resolve().glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        parser.error("Provide a dist directory containing exactly one wheel and one sdist")
    wheel, sdist = wheels[0], sdists[0]
    root = args.root.resolve()
    script_root = root.parent / f"{root.name}-sdist"
    if root.exists() or script_root.exists():
        parser.error("Choose new output and sdist-extraction directories")

    with tarfile.open(sdist, "r:*") as archive:
        members = [member for member in archive.getmembers()
                   if member.isfile() and member.name.endswith("/tools/validate_resident_continuity.py")]
        if len(members) != 1:
            parser.error("The sdist must contain one resident-continuity validator")
        stream = archive.extractfile(members[0])
        if stream is None:
            parser.error("Could not read the validator from the sdist")
        validator_source = stream.read()

    validator = script_root / "tools" / "validate_resident_continuity.py"
    validator.parent.mkdir(parents=True)
    validator.write_bytes(validator_source)
    subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "nymph-toolkit"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", str(wheel)], check=True)
    subprocess.run([
        sys.executable, "-W", "error", str(validator),
        "--root", str(root), "--commit", args.commit, "--wheel", str(wheel), "--sdist", str(sdist),
        "--conditions", "Windows CI exact wheel/sdist provenance smoke", "--duration", "6", "--interval", "1",
    ], check=True)
    print(f"PASS: resident continuity used the built wheel and validator from {sdist.name}")


if __name__ == "__main__":
    main()

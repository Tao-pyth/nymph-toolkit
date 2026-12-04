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
        members = archive.getmembers()
        required = {
            "tools/validate_resident_continuity.py": "tools/validate_resident_continuity.py",
            "examples/interaction_setup.py": "examples/interaction_setup.py",
        }
        for suffix, relative in required.items():
            matches = [member for member in members if member.isfile() and member.name.endswith("/" + suffix)]
            if len(matches) != 1:
                parser.error(f"The sdist must contain one {suffix}")
            stream = archive.extractfile(matches[0])
            if stream is None:
                parser.error(f"Could not read {suffix} from the sdist")
            destination = script_root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(stream.read())

    validator = script_root / "tools" / "validate_resident_continuity.py"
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

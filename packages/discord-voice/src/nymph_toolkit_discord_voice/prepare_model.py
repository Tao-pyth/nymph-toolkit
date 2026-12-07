"""Fetch and verify the supported ASR model; Runtime never downloads it."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile

from ._model_files import MANIFEST, verify_model


def _manifest():
    value = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if type(value) is not dict or not {"model_id", "source", "archive_bytes", "archive_sha256", "files"} <= value.keys():
        raise ValueError("Voice model manifest is invalid")
    if (type(value["model_id"]) is not str or not value["model_id"]
            or Path(value["model_id"]).name != value["model_id"]
            or type(value["archive_bytes"]) is not int or value["archive_bytes"] <= 0
            or type(value["archive_sha256"]) is not str or len(value["archive_sha256"]) != 64
            or type(value["files"]) is not dict or not value["files"]):
        raise ValueError("Voice model manifest is invalid")
    return value


def _extract(archive, destination, manifest):
    expected_prefix = manifest["model_id"] + "/"
    expected_files = manifest["files"]
    with zipfile.ZipFile(archive) as package:
        for item in package.infolist():
            if item.is_dir():
                continue
            name = item.filename.removeprefix(expected_prefix)
            if name == item.filename or name not in expected_files:
                raise ValueError("Unexpected model archive member")
            spec = expected_files[name]
            if type(spec) is not dict or type(spec.get("bytes")) is not int or item.file_size != spec["bytes"]:
                raise ValueError("Voice model file size mismatch")
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            count = 0
            with package.open(item) as source, target.open("xb") as output:
                while data := source.read(1024 * 1024):
                    count += len(data)
                    if count > spec["bytes"]:
                        raise ValueError("Voice model file exceeds its declared size")
                    digest.update(data)
                    output.write(data)
            if count != spec["bytes"] or digest.hexdigest() != spec["sha256"]:
                raise ValueError("Voice model file hash mismatch")


def prepare(destination):
    """Install the one supported model atomically, reusing only a verified copy."""
    manifest = _manifest()
    destination = Path(destination).resolve()
    if destination.exists():
        verify_model(destination)
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ntk-voice-model-", dir=destination.parent) as directory:
        temporary = Path(directory)
        archive = temporary / "model.zip"
        size, digest = 0, hashlib.sha256()
        with urllib.request.urlopen(manifest["source"], timeout=60) as source, archive.open("wb") as target:
            while data := source.read(1024 * 1024):
                size += len(data)
                if size > manifest["archive_bytes"]:
                    raise ValueError("Model download exceeds its expected size")
                digest.update(data)
                target.write(data)
        if size != manifest["archive_bytes"] or digest.hexdigest() != manifest["archive_sha256"]:
            raise ValueError("Downloaded model archive size or hash mismatch")
        extracted = temporary / "model"
        extracted.mkdir()
        _extract(archive, extracted, manifest)
        verify_model(extracted)
        if destination.exists():
            raise FileExistsError("Model destination appeared during installation")
        extracted.rename(destination)
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args(argv)
    print("Verified model:", prepare(args.destination))


if __name__ == "__main__":
    main()

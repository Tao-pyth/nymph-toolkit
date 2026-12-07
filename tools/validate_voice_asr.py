"""Exercise real optional Vosk on silence; optional authorized speech WAV adds a speech check."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path, PurePosixPath
import stat
import sys
import tempfile
import time
from zipfile import ZipFile


_VOICE_ZIP_ROOT_FILES = {"adapter.toml", "README.md", "LICENSE"}
_VOICE_ZIP_SOURCE_PREFIX = "src/nymph_toolkit_discord_voice/"


def _extract_voice_zip(archive_path: Path, destination: Path) -> None:
    """Extract only metadata and source members from an official Voice ZIP."""
    seen = set()
    with ZipFile(archive_path) as archive:
        for item in archive.infolist():
            name = item.filename
            member = PurePosixPath(name)
            if (not name or "\\" in name or ":" in name or member.is_absolute() or member.as_posix() != name
                    or any(part in {"", ".", ".."} for part in member.parts)
                    or item.is_dir()):
                raise ValueError("Unexpected Voice ZIP member")
            mode = item.external_attr >> 16
            file_type = stat.S_IFMT(mode)
            if stat.S_ISLNK(mode) or file_type not in (0, stat.S_IFREG):
                raise ValueError("Unexpected Voice ZIP member")
            if name not in _VOICE_ZIP_ROOT_FILES and not name.startswith(_VOICE_ZIP_SOURCE_PREFIX):
                raise ValueError("Unexpected Voice ZIP member")
            key = name.casefold()
            if key in seen:
                raise ValueError("Duplicate Voice ZIP member")
            seen.add(key)
        if _VOICE_ZIP_SOURCE_PREFIX + "__init__.py" not in seen:
            raise ValueError("Voice ZIP source is incomplete")
        archive.extractall(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--adapter-zip", type=Path, help="Validate the standalone Discord Voice ZIP implementation")
    parser.add_argument("--wav", type=Path)
    parser.add_argument("--expected-text", help="Expected transcript after whitespace removal")
    args = parser.parse_args()
    if bool(args.wav) != bool(args.expected_text): parser.error("Speech validation requires both --wav and --expected-text")
    temporary = None
    if args.adapter_zip:
        temporary = tempfile.TemporaryDirectory(prefix="ntk-voice-zip-")
        extracted = Path(temporary.name)
        _extract_voice_zip(args.adapter_zip, extracted)
        sys.path.insert(0, str(extracted / "src"))
        from nymph_toolkit_discord_voice._audio import Processor
    else:
        from nymph_toolkit.adapters.discord_voice._audio import Processor
    started = time.monotonic()
    try:
        processor = Processor(str(args.model.resolve()))
        result = processor.process(bytes(48000 * 4))
        assert result["asr"] == dict(text="", words=[]), result["asr"]
        assert result["features"] == dict(duration_seconds=1, rms=0, peak=0, zero_crossing_rate=0)
        if args.wav:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
            from voice_audio_demo import audio
            result = processor.process(audio(args.wav))
            assert "".join(result["asr"]["text"].split()) == "".join(args.expected_text.split())
            assert result["asr"]["words"] and result["features"]["rms"] > 0
        print(json.dumps(dict(model=result["asr_model"], implementation="zip" if args.adapter_zip else "wheel",
                              silence="PASS", speech="PASS" if args.wav else "not requested",
                              seconds=time.monotonic() - started), ensure_ascii=False))
    finally:
        if temporary is not None:
            sys.path.remove(str(Path(temporary.name) / "src"))
            temporary.cleanup()


if __name__ == "__main__": main()

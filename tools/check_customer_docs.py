"""Check reviewed source hashes and the current customer Markdown/PDF/HTML set."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tomllib
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
RECORD = "docs/customer-guide.sources.json"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compact_text(text):
    # Chromium's CJK fonts may extract Kangxi radicals for equivalent ideographs.
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def inputs(root):
    paths = [root / "pyproject.toml"]
    paths += [p for p in (root / "tools/customer-docs").glob("*")
              if p.is_file() and p.name != "check-diagnostics.mjs"]
    paths += list(root.glob("*.md"))
    paths += [p for p in (root / "docs").rglob("*.md")
              if p != root / "docs/validation/customer-guide.md"
              and p.name != "NTK-Core-v0.1-Handoff-ja.md"]
    for folder in ("src", "examples", "packages"):
        paths += [p for p in (root / folder).rglob("*")
                  if p.is_file() and p.suffix in {".py", ".mjs", ".json", ".yaml", ".css", ".html", ".js", ".toml", ".md"}
                  and "node_modules" not in p.relative_to(root / folder).parts]
    paths += [root / "docs/contracts-v1.json"]
    return {p.relative_to(root).as_posix(): digest(p) for p in sorted(set(paths))}


def validate(root=ROOT):
    record = json.loads((root / RECORD).read_text(encoding="utf-8"))
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert record["schema"] == 1 and record["version"] == version, "Customer guide target version is stale"
    assert record["status"] in ("development", "released")
    assert re.fullmatch(r"\d+\.\d+\.\d+", record["published_version"])
    if record["status"] == "released":
        assert record["published_version"] == version
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", record["reviewed_on"])
    assert record["review_note"].strip(), "Record the content review before refreshing hashes"
    status = "開発候補" if record["status"] == "development" else "公開済み"
    heading = f"**Nymph Toolkit / 対象 v{version}（{status}） / 公開版 v{record['published_version']} / {record['reviewed_on']}**"
    guide = (root / "docs/customer-guide.md").read_text(encoding="utf-8")
    assert guide.splitlines()[2:3] == [heading], "Customer cover metadata is stale"
    for section in guide.split("\n<!-- pagebreak -->\n"):
        assert re.search(r"^#{1,2} .+$", section, re.M), "Customer page requires a title"
        assert len(re.findall(r"^```", section, re.M)) % 2 == 0, "Unclosed customer code or diagram"
    current = inputs(root)
    changed = sorted(p for p in current.keys() | record["sources"].keys() if current.get(p) != record["sources"].get(p))
    assert not changed, "Customer guide review required for: " + ", ".join(changed)
    return record


def check_review(record, previous):
    if record["sources"] != previous["sources"]:
        assert record["review_note"].strip() != previous["review_note"].strip(), (
            "Reviewed inputs changed. Record the impact or the reason for no customer change.")


def check_release(manifest, target, now):
    if not re.fullmatch(r"[0-9a-f]{40}", target) or manifest["reference"] != target:
        raise ValueError("Release SHA does not match the customer documents")
    if manifest.get("purpose") != "release" or manifest["working_tree_dirty"] is not False:
        raise ValueError("A development preview cannot be released")
    age = now - datetime.fromisoformat(manifest["generated_at"])
    if not timedelta(0) <= age < timedelta(days=90):
        raise ValueError("Release build has expired or has an invalid timestamp")


def artifacts(directory, root=ROOT, *, render_dir=None, require_clean=False, release_sha=None, record=None):
    if record is None:
        record = validate(root)
    stem = f"NTK-v{record['version']}-Customer-Guide-ja"
    manifest = json.loads((directory / (stem + ".json")).read_text(encoding="utf-8"))
    assert manifest["source_sha256"] == digest(root / "docs/customer-guide.md")
    assert manifest["review_sha256"] == digest(root / RECORD)
    assert manifest["version"] == record["version"] and manifest["status"] == record["status"]
    assert re.fullmatch(r"[0-9a-f]{40}", manifest["reference"]), "Artifacts must refer to an immutable commit"
    if release_sha is not None:
        check_release(manifest, release_sha, datetime.now(timezone.utc))
    if require_clean or release_sha is not None:
        assert manifest["working_tree_dirty"] is False, "Uncommitted preview is not a distributable artifact"
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
        assert manifest["reference"] == head, "Artifacts do not refer to the checked-out commit"
        assert not subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip(), "Checkout has uncommitted changes"
    generator = ("tools/customer-docs/build.mjs", "tools/customer-docs/print.css",
                 "tools/customer-docs/package.json", "tools/customer-docs/pnpm-lock.yaml")
    assert manifest["generator_inputs"] == {p: digest(root / p) for p in generator}, "Generator inputs changed"
    assert set(manifest["files"]) == {stem + ext for ext in (".md", ".pdf", ".html")}
    for name, expected in manifest["files"].items():
        assert digest(directory / name) == expected, f"Artifact missing or modified: {name}"
    assert (directory / (stem + ".md")).read_bytes() == (root / "docs/customer-guide.md").read_bytes()
    html = (directory / (stem + ".html")).read_text(encoding="utf-8")
    assert '<script' not in html.lower(), "Saved HTML must be self-contained"
    assert f'content="{manifest["source_sha256"]}"' in html
    assert f'content="{manifest["reference"]}"' in html
    purpose = "release" if release_sha is not None else "preview"
    assert manifest["purpose"] == purpose
    assert f'<meta name="ntk-purpose" content="{purpose}">' in html
    assert html.count('<article class="sheet ') == manifest["pages"]
    assert html.count('<figure class="diagram">') == manifest["diagrams"]
    from pypdf import PdfReader
    import pypdfium2
    pdf = PdfReader(directory / (stem + ".pdf"))
    assert len(pdf.pages) == manifest["pages"] == len(manifest["inspection"]["pages"])
    assert manifest["inspection"]["diagrams"] == manifest["diagrams"]
    sections = (root / "docs/customer-guide.md").read_text(encoding="utf-8").split("\n<!-- pagebreak -->\n")
    assert len(sections) == len(pdf.pages)
    assert sum(section.count("```mermaid\n") for section in sections) == manifest["diagrams"]
    if render_dir is not None:
        render_dir.mkdir(parents=True, exist_ok=True)
    with pypdfium2.PdfDocument(directory / (stem + ".pdf")) as rendered:
        assert len(rendered) == len(pdf.pages)
        for i, (page, section, measured) in enumerate(zip(pdf.pages, sections, manifest["inspection"]["pages"]), 1):
            assert measured["availableGap"] >= 10 and not measured["outside"]
            title = re.search(r"^#{1,2} (.+)$", section, re.M).group(1)
            assert abs(float(page.mediabox.width) - 595.28) < 2 and abs(float(page.mediabox.height) - 841.89) < 2
            rendered_page = rendered[i - 1]
            try:
                # PDFium preserves Chromium/Noto CJK punctuation; pypdf can
                # substitute U+2027 for U+30FB when decoding these font maps.
                text_page = rendered_page.get_textpage()
                try:
                    text = text_page.get_text_range()
                finally:
                    text_page.close()
                assert ("開発プレビュー" in compact_text(text)) == (purpose == "preview"), f"Wrong purpose on page {i}"
                assert compact_text(title) in compact_text(text), f"PDF page {i} title missing: expected {title!r}, extracted {text[:400]!r}"
                assert len(text.strip()) > 80 and "\ufffd" not in text, f"PDF page {i} text is missing/corrupt"
                if render_dir is not None:
                    bitmap = rendered_page.render(scale=1.4)
                    try:
                        bitmap.to_pil().save(render_dir / f"page-{i:02}.png")
                    finally:
                        bitmap.close()
            finally:
                rendered_page.close()
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="After reviewing content, refresh input hashes")
    parser.add_argument("--review-note")
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--render-dir", type=Path)
    parser.add_argument("--require-clean", action="store_true")
    parser.add_argument("--review-base", help="Previous reviewed commit for review-note comparison")
    parser.add_argument("--release-sha", help="Require a fresh release build for this exact commit")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Validation requires Python assertions")
    if (args.require_clean or args.release_sha is not None) and not args.artifacts:
        parser.error("--require-clean and --release-sha require --artifacts")
    if args.write:
        if not args.review_note or not args.review_note.strip():
            parser.error("--write requires --review-note describing the content review")
        record = json.loads((ROOT / RECORD).read_text(encoding="utf-8"))
        record["sources"] = inputs(ROOT)
        record["review_note"] = args.review_note
        (ROOT / RECORD).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if args.render_dir and not args.artifacts:
        parser.error("--render-dir requires --artifacts")
    record = validate()
    if args.review_base is not None:
        if not re.fullmatch(r"[0-9a-f]{40}", args.review_base):
            parser.error("Expected a full merge base SHA")
        previous = subprocess.check_output(["git", "show", f"{args.review_base}:{RECORD}"], cwd=ROOT)
        check_review(record, json.loads(previous))
    if args.artifacts:
        result = artifacts(args.artifacts, record=record, render_dir=args.render_dir, require_clean=args.require_clean,
                           release_sha=args.release_sha)
        print(f"PASS: customer Markdown/PDF/HTML v{record['version']}, {result['pages']} pages, {result['diagrams']} diagrams")
    else:
        print(f"PASS: customer guide v{record['version']} matches {len(record['sources'])} reviewed inputs")


if __name__ == "__main__":
    main()

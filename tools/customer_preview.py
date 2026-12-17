"""Check customer documents and decide whether a scheduled preview is due."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
import subprocess
import sys

from tools.check_customer_docs import RECORD, ROOT, check_review, digest, validate
from tools.check_docs import check_markdown

JST = timezone(timedelta(hours=9))
ANCHOR = date(2026, 12, 15)
WORKFLOW = ".github/workflows/customer-docs.yml"
ACTION = ".github/actions/customer-docs/action.yml"


def due(timestamp):
    day = datetime.fromisoformat(timestamp).astimezone(JST).date()
    return (day - ANCHOR).days % 3 == 0


def fingerprint(root=ROOT, *, record=None):
    if record is None:
        record = validate(root)
    source = (root / "docs/customer-guide.md").read_text(encoding="utf-8")
    # Exclude only the validated cover's review date, never dates in the body.
    lines = source.split("\n")
    lines[2] = lines[2].removesuffix(f" / {record['reviewed_on']}**") + "**"
    content = "\n".join(lines)
    paths = [WORKFLOW, ACTION, "tools/check_customer_docs.py", "tools/customer_preview.py"]
    paths.extend(p.relative_to(root).as_posix() for p in (root / "tools/customer-docs").iterdir()
                 if p.is_file() and p.name != "check-diagnostics.mjs")
    data = {
        "guide": content,
        "metadata": {k: record[k] for k in ("version", "published_version", "status")},
        "inputs": {p: digest(root / p) for p in paths},
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def api(path):
    result = subprocess.check_output(
        ["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/{path}"], timeout=30)
    return json.loads(result)


def should_build(current, key, fetch=api):
    # Use the original run date on retries. Only scheduled main runs may establish a baseline.
    if not due(current["created_at"]):
        return False
    history = fetch(f"workflows/{current['workflow_id']}/runs?branch=main&event=schedule&per_page=100")
    for run in sorted(history["workflow_runs"], key=lambda r: r["run_number"], reverse=True):
        if run["run_number"] >= current["run_number"] or not due(run["created_at"]):
            continue
        if run["conclusion"] != "success":
            return True
        # A successful comparison with no build must not replace the last actual preview.
        jobs = fetch(f"runs/{run['id']}/attempts/{run['run_attempt']}/jobs")["jobs"]
        render = [j["conclusion"] for j in jobs if j["name"] == "Render customer documents"]
        if render == ["skipped"]:
            continue
        if render != ["success"]:
            return True
        expected = f"customer-preview-{run['head_sha']}-{key}-{run['run_attempt']}"
        artifacts = fetch(f"runs/{run['id']}/artifacts")["artifacts"]
        return not any(a["name"] == expected and not a["expired"] and a["size_in_bytes"] > 0
                       for a in artifacts)
    return True


def quality_checks():
    """Run once per due comparison, manual build or release tag."""
    if not __debug__:
        raise SystemExit("Validation requires Python assertions")
    subprocess.run([sys.executable, "-W", "error", "-m", "unittest", "tools.customer_checks"],
                   cwd=ROOT, check=True)
    check_markdown(customer=True)
    # Follow integration history, including a merge that introduced a new record.
    revisions = subprocess.check_output(
        ["git", "log", "--first-parent", "-2", "--format=%H", "--", RECORD],
        text=True, cwd=ROOT).splitlines()
    if len(revisions) != 2:
        raise SystemExit("Review history missing. Use a full checkout of the repository.")
    current, previous = revisions
    print(f"Review merged PRs, linked issues, ADRs and validation since {current}", flush=True)
    subprocess.run(["git", "log", "--first-parent", "--format=%h %s", current + "..HEAD"],
                   cwd=ROOT, check=True)
    record = validate()
    baseline = subprocess.check_output(["git", "show", f"{previous}:{RECORD}"], cwd=ROOT)
    check_review(record, json.loads(baseline))
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Run the dedicated quality gate only")
    if parser.parse_args().check:
        quality_checks()
        return
    if os.environ["GITHUB_REF"] != "refs/heads/main" or os.environ["GITHUB_EVENT_NAME"] != "schedule":
        raise SystemExit("Only scheduled main runs compare previews")
    current = api(f"runs/{os.environ['GITHUB_RUN_ID']}")
    if not due(current["created_at"]):
        print("Not a preview day in Japan")
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("build=false", file=output)
        return
    key = fingerprint(record=quality_checks())
    try:
        build = should_build(current, key)
    except (subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        print(f"Cannot establish a successful baseline ({type(error).__name__}), rendering")
        build = True
    print(f"Scheduled {current['created_at']}, fingerprint {key}, render={build}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"build={str(build).lower()}", file=output)
        print(f"key={key}", file=output)


if __name__ == "__main__":
    main()

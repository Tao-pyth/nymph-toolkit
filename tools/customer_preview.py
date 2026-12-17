"""Decide whether to render a development preview on the scheduled main run."""

# SPDX-License-Identifier: Apache-2.0
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
import subprocess

from tools.check_customer_docs import ROOT, digest, validate

JST = timezone(timedelta(hours=9))
ANCHOR = date(2026, 12, 15)
WORKFLOW = ".github/workflows/customer-docs.yml"
ACTION = ".github/actions/customer-docs/action.yml"


def due(timestamp):
    day = datetime.fromisoformat(timestamp).astimezone(JST).date()
    return (day - ANCHOR).days % 3 == 0


def fingerprint(root=ROOT):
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


def main():
    if os.environ["GITHUB_REF"] != "refs/heads/main" or os.environ["GITHUB_EVENT_NAME"] != "schedule":
        raise SystemExit("Only scheduled main runs compare previews")
    key = fingerprint()
    current = api(f"runs/{os.environ['GITHUB_RUN_ID']}")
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

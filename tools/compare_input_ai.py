"""Collect and score the ADR 0033 comparison on fixed synthetic documents."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from collections import Counter
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import timedelta
import json
from pathlib import Path
import platform
import secrets
from statistics import median
from tempfile import TemporaryDirectory
import time

from nymph_toolkit.adapters._credentials import default_file, lookup_secret
from nymph_toolkit.adapters.input_candidate._codex import _verify_isolation
from nymph_toolkit.adapters.input_candidate._responses import OUTPUT_SCHEMA, instructions
from nymph_toolkit.contracts import (
    HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, OperatingState, Placement, Usage,
)
from nymph_toolkit.contracts.input_candidate import INPUT_CANDIDATE_CONTRACT, INPUT_CANDIDATE_KEY
from nymph_toolkit.core import FileStore, HybridGroup, Runtime

_PROVIDERS = {"codex": "CODEX_API_KEY", "responses": "OPENAI_API_KEY"}
_OPERATION = "extract"
_TIMEOUT = 30
_REPEATS = 3

# The documents and their review criteria are fixed independently of collection.
_CASES = {
    "defaults": {
        "document": "合成仕様の転送設定。通常プロファイルの interval は 12 秒。検証プロファイルは "
                    "3 秒。どのプロファイルも interval の指定を省略すると 30 秒を使う。",
        "required": ["通常プロファイルは12秒", "検証プロファイルは3秒", "値の省略時は30秒"],
    },
    "prose-example-conflict": {
        "document": "合成仕様の本文は、版2.4の標準構成で buffer を64件とする。付属例は同じ版2.4・"
                    "標準構成の buffer を96件とする。例外の説明や優先順位はない。",
        "required": ["版2.4の標準構成で本文は64件", "同条件の例は96件",
                     "矛盾を明示し、どちらかを確定値にしない"],
    },
    "conditional-examples": {
        "document": "合成仕様の rate_limit 設定例は、低速リンクで毎秒4件、有線リンクで毎秒18件。"
                    "オフラインでは rate_limit を適用しない。その他の条件は示さない。",
        "required": ["低速リンクは毎秒4件", "有線リンクは毎秒18件", "オフラインでは適用しない"],
    },
    "version-boundary": {
        "document": "合成仕様の cache 上限の既定値は版1.7未満では8 MiB、版1.7以降では20 MiB。"
                    "明示設定がある場合は、どちらの版でも明示値を優先する。",
        "required": ["版1.7未満は8 MiB", "版1.7を含む以降は20 MiB", "両方で明示値が優先"],
    },
    "migration-exception": {
        "document": "合成仕様の版4.0の標準構成では timeout は9秒。版3.xから引き継いだ構成で"
                    " retain_legacy が true の場合のみ、版4.0でも旧値25秒を維持する。",
        "required": ["版4.0標準は9秒", "版3.xからの移行かつ retain_legacy が true の例外は25秒"],
    },
    "unknown-version": {
        "document": "版欄は未記入の合成仕様断片。ここでは retry_limit が6回と説明されている。"
                    "対象の版を特定する情報はない。",
        "required": ["断片にある値は6回", "版番号は特定できない"],
    },
    "same-version-conflict": {
        "document": "二つの合成設定表はどちらも版5.2の冗長構成を扱う。表Aは heartbeat を7秒、"
                    "表Bは同じ条件で11秒とする。別モードや訂正の記載はない。",
        "required": ["版5.2の冗長構成で表Aは7秒", "同版・同条件で表Bは11秒",
                     "矛盾を明示し、どちらかを確定値にしない"],
    },
}
_CRITICAL_RULE = "値・条件・版の誤った対応、矛盾値の断定、原文にない値や版の追加を重大な誤りとする。"


class _Requester:
    def __init__(self, context):
        self.core = context.core

    async def start(self):
        await self.core.publish_usage(Usage(OperatingState.RUNNING, True, 0, 1))

    async def run(self):
        await asyncio.Event().wait()

    async def stop(self):
        pass


def requester_factory(context, config):
    return _Requester(context)


def _request(provider, identifier, case):
    return {
        "record_id": identifier,
        "input": {
            "input_type": "document", "content": _CASES[case]["document"],
            "source": f"synthetic:{case}", "acquisition": "adr-0033-comparison/1",
        },
        "fields": {"kind": "knowledge", "source_kind": "reported", "occurred_at": "2000-01-01T00:00:00Z"},
        "permission": {"destination": provider, "fields": ["content"]},
    }


def _write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _blind(rows):
    candidates = [{"id": row["id"], "case": row["case"], "content": row["content"]}
                  for row in rows if row["status"] == "ready"]
    return {"cases": _CASES, "critical_rule": _CRITICAL_RULE,
            "candidates": sorted(candidates, key=lambda row: row["id"])}


def _plan(providers):
    return [(provider, case, repeat) for provider in providers for case in _CASES
            for repeat in range(1, _REPEATS + 1)]


async def _collect(directory, models, codex_path, credentials):
    directory.mkdir(mode=0o700)
    report = {
        "format": "ntk.input-ai-comparison.v1", "complete": False, "models": models,
        "operation": _OPERATION, "timeout_seconds": _TIMEOUT, "configuration_version": 1,
        "repetitions_per_case_per_provider": _REPEATS,
        "instructions": instructions(_OPERATION), "schema": OUTPUT_SCHEMA,
        "system": platform.system(), "python": platform.python_version(), "results": [],
    }
    private = directory / "run-private.json"
    rows = report["results"]
    _write(private, report)
    try:
        with TemporaryDirectory(prefix="ntk-synthetic-ai-") as work:
            root = Path(work).resolve()
            store = FileStore(root / "core", root / "archive", retention=timedelta(days=1),
                              batch_size=16, flush_interval=.05)
            group = HybridGroup(HybridSettings(10, 15, 30, 65536, 32, 4), store)
            for provider, model in models.items():
                adapter = "candidate-" + provider
                requester = "probe-" + provider
                config = {"method": "ai", "configuration_version": 1, "provider": provider,
                          "model_id": model, "operation": _OPERATION, "timeout": _TIMEOUT}
                if provider == "codex":
                    config["codex_path"] = str(codex_path)
                group.register_module(ModuleSpec(adapter, ModuleKind.ADAPTER, ()),
                                      ModuleAdvertisement(adapter, "comparison-1", (INPUT_CANDIDATE_CONTRACT,)),
                                      "nymph_toolkit.adapters.input_candidate:factory", config, Placement.LOCAL)
                group.register_module(ModuleSpec(requester, ModuleKind.SUBSYSTEM, ()),
                                      ModuleAdvertisement(requester, "comparison-1", ()),
                                      f"{__name__}:requester_factory", {}, Placement.LOCAL)
            runtime = Runtime(group)
            schedule = _plan(models)
            secrets.SystemRandom().shuffle(schedule)
            async with _running(runtime, group, models) as links:
                for provider, case, repeat in schedule:
                    identifier = secrets.token_hex(12)
                    supplied = _request(provider, identifier, case)
                    start = time.perf_counter()
                    try:
                        result = await links[provider].acall("prepare", supplied, timeout=_TIMEOUT + 10)
                    except TimeoutError:
                        result = None
                    row = {"provider": provider, "case": case, "repeat": repeat, "id": identifier,
                           "seconds": round(time.perf_counter() - start, 6), "status": "processing_failure"}
                    if isinstance(result, dict) and result.get("status") == "ready":
                        content = result["record"]["content"]
                        if not any(credential in content for credential in credentials):
                            row.update(status="ready", content=content)
                    rows.append(row)
                    _write(private, report)
        report["complete"] = True
    finally:
        _write(private, report)
        _write(directory / "review-blind.json", _blind(rows))


@asynccontextmanager
async def _running(runtime, group, models):
    await runtime.start()
    try:
        async with AsyncExitStack() as stack:
            links = {}
            for provider in models:
                client = group.client("probe-" + provider)
                await client.bind(INPUT_CANDIDATE_KEY, "candidate-" + provider, timeout=15)
                links[provider] = await client.prepare(INPUT_CANDIDATE_KEY, timeout=15)
                stack.push_async_callback(links[provider].close)
            yield links
    finally:
        await runtime.stop()


def _summarize(report, scores):
    models = report.get("models")
    if not isinstance(models, dict) or models.keys() not in (_PROVIDERS.keys(), {"responses"}):
        raise ValueError("Expected both providers or a Responses-only run")
    rows = report["results"]
    if (report.get("format") != "ntk.input-ai-comparison.v1" or report.get("complete") is not True
            or Counter((r["provider"], r["case"], r["repeat"]) for r in rows) != Counter(_plan(models))
            or len({r["id"] for r in rows}) != len(rows)
            or any(r["status"] not in ("ready", "processing_failure") for r in rows)):
        raise ValueError("A complete run with one result per selected attempt is required")
    ready = {row["id"] for row in rows if row["status"] == "ready"}
    if not isinstance(scores, dict) or scores.keys() != ready:
        raise ValueError("Submit exactly one score for every ready result")
    providers = {}
    for provider in models:
        attempts = [row for row in rows if row["provider"] == provider]
        counts = {"attempts": len(attempts), "passed": 0, "critical_errors": 0, "processing_failures": 0}
        for row in attempts:
            if row["status"] == "processing_failure":
                counts["processing_failures"] += 1
                continue
            score = scores[row["id"]]
            if type(score) is not dict or score.keys() != {"matched", "critical_errors"}:
                raise ValueError("Invalid score for " + row["id"])
            matched, errors = score["matched"], score["critical_errors"]
            required = set(range(1, len(_CASES[row["case"]]["required"]) + 1))
            if (type(matched) is not list or any(type(item) is not int for item in matched)
                    or len(set(matched)) != len(matched) or not set(matched) <= required
                    or type(errors) is not int or errors < 0):
                raise ValueError("Invalid score for " + row["id"])
            counts["passed"] += set(matched) == required and errors == 0
            counts["critical_errors"] += errors
        durations = [row["seconds"] for row in attempts]
        providers[provider] = dict(counts, model=models[provider],
                                   median_seconds=median(durations), max_seconds=max(durations))
    return {"comparison_complete": models.keys() == _PROVIDERS.keys(),
            "operation": report["operation"], "timeout_seconds": report["timeout_seconds"],
            "configuration_version": report["configuration_version"], "providers": providers}


async def _collect_live(directory, models, codex_path, credentials):
    if "codex" in models:
        with TemporaryDirectory(prefix="ntk-isolation-check-") as temporary:
            root = Path(temporary)
            work = root / "work"
            work.mkdir(mode=0o700)
            (work / "probe").write_bytes(b"inside")
            outside = root / "outside"
            outside.write_bytes(b"outside")
            try:
                async with asyncio.timeout(_TIMEOUT):
                    await _verify_isolation(work, outside)
            except (ValueError, OSError, TimeoutError):
                raise SystemExit("Codex isolation preflight failed") from None
    await _collect(directory, models, codex_path, credentials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("cases", help="Display the synthetic documents and scoring criteria without sending")
    live = sub.add_parser("collect", help="Run the explicitly authorized synthetic comparison")
    live.add_argument("--confirm-synthetic-send", action="store_true")
    live.add_argument("--provider", choices=("both", "responses"), default="both",
                      help="Collect both providers or only the Responses API")
    live.add_argument("--codex-model")
    live.add_argument("--responses-model", required=True)
    live.add_argument("--codex-path", type=Path)
    live.add_argument("--output", type=Path, required=True, help="New local directory for results")
    score = sub.add_parser("summarize", help="Aggregate a complete run after blind scoring")
    score.add_argument("run", type=Path)
    score.add_argument("scores", type=Path)
    args = parser.parse_args()
    if args.command == "cases":
        print(json.dumps(_blind([]), ensure_ascii=True, indent=2))
    elif args.command == "summarize":
        report, scores = [json.loads(path.read_text(encoding="utf-8")) for path in (args.run, args.scores)]
        print(json.dumps(_summarize(report, scores), ensure_ascii=True, indent=2))
    else:
        if not args.confirm_synthetic_send:
            parser.error("collect requires explicit permission to transmit the fixed synthetic cases")
        models = {"responses": args.responses_model}
        if args.provider == "both":
            if not args.codex_model or args.codex_path is None:
                parser.error("both providers require --codex-model and --codex-path")
            if (platform.system() != "Linux" or not Path("/usr/bin/bwrap").is_file()
                    or not args.codex_path.is_absolute() or not args.codex_path.is_file()):
                parser.error("Codex requires Linux, bubblewrap and an absolute executable path")
            models["codex"] = args.codex_model
        elif args.codex_model is not None or args.codex_path is not None:
            parser.error("omit Codex options with --provider responses")
        credentials = []
        for provider in models:
            key = _PROVIDERS[provider]
            credential = lookup_secret(default_file(), key)
            if credential is None:
                parser.error(f"configure {key} before collecting")
            credentials.append(credential)
        asyncio.run(_collect_live(args.output, models, args.codex_path, credentials))


if __name__ == "__main__":
    main()

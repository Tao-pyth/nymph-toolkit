"""Collect and score Responses API candidates on the ADR 0033 synthetic documents."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from collections import Counter
from contextlib import asynccontextmanager
from datetime import timedelta
import json
from pathlib import Path
import platform
import secrets
from statistics import median
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch

from nymph_toolkit.adapters._credentials import default_file, lookup_secret
from nymph_toolkit.adapters.input_candidate import _Preparation
from nymph_toolkit.adapters.input_candidate._responses import OUTPUT_SCHEMA, instructions
from nymph_toolkit.adapters.input_candidate._structured import StructuredOutputError
from nymph_toolkit.contracts import (
    HybridSettings, ModuleAdvertisement, ModuleKind, ModuleSpec, OperatingState, Placement, Usage,
)
from nymph_toolkit.contracts.input_candidate import INPUT_CANDIDATE_CONTRACT, INPUT_CANDIDATE_KEY
from nymph_toolkit.core import FileStore, HybridGroup, Runtime

_PROVIDER = "responses"
_API_KEY = "OPENAI_API_KEY"
_ADAPTER = "candidate-responses"
_REQUESTER = "probe-responses"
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


def _request(identifier, case):
    return {
        "record_id": identifier,
        "input": {
            "input_type": "document", "content": _CASES[case]["document"],
            "source": f"synthetic:{case}", "acquisition": "adr-0033-comparison/1",
        },
        "fields": {"kind": "knowledge", "source_kind": "reported", "occurred_at": "2000-01-01T00:00:00Z"},
        "permission": {"destination": _PROVIDER, "fields": ["content"]},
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


def _plan():
    return [(case, repeat) for case in _CASES for repeat in range(1, _REPEATS + 1)]


def _failure_reason(error):
    if isinstance(error, StructuredOutputError):
        # Never retain exception text or arbitrary attributes in the report.
        if error.code in (
            "shape", "claim_quote", "claim_value", "claim_source", "scope_name", "scope_version",
            "scope_condition", "setting_values", "value_kind_conflict", "priority_quote", "priority_source",
            "note_excerpt", "mixed_content", "empty_content",
        ):
            return error.code
    elif isinstance(error, ValueError):
        return "response_envelope"
    if type(error).__module__.startswith("httpx"):
        from httpx import HTTPStatusError, RequestError, TimeoutException
        if isinstance(error, HTTPStatusError):
            return "http_status"
        if isinstance(error, TimeoutException):
            return "http_timeout"
        if isinstance(error, RequestError):
            return "http_transport"
    return "unclassified"


async def _collect(directory, model, credential):
    directory.mkdir(mode=0o700)
    report = {
        "format": "ntk.input-ai-comparison.v1", "complete": False, "models": {_PROVIDER: model},
        "operation": _OPERATION, "timeout_seconds": _TIMEOUT, "configuration_version": 1,
        "repetitions_per_case_per_provider": _REPEATS,
        "instructions": instructions(_OPERATION), "schema": OUTPUT_SCHEMA,
        "system": platform.system(), "python": platform.python_version(), "results": [],
    }
    private = directory / "run-private.json"
    rows = report["results"]
    _write(private, report)
    call_external = _Preparation._call_external
    reason = None

    async def observe_failure(adapter, content):
        nonlocal reason
        try:
            return await call_external(adapter, content)
        except Exception as error:
            reason = _failure_reason(error)
            raise

    try:
        with (
            TemporaryDirectory(prefix="ntk-synthetic-ai-") as work,
            patch.object(_Preparation, "_call_external", observe_failure),
        ):
            root = Path(work).resolve()
            store = FileStore(root / "core", root / "archive", retention=timedelta(days=1),
                              batch_size=16, flush_interval=.05)
            group = HybridGroup(HybridSettings(10, 15, 30, 65536, 32, 4), store)
            config = {"method": "ai", "configuration_version": 1, "provider": _PROVIDER,
                      "model_id": model, "operation": _OPERATION, "timeout": _TIMEOUT}
            group.register_module(ModuleSpec(_ADAPTER, ModuleKind.ADAPTER, ()),
                                  ModuleAdvertisement(_ADAPTER, "comparison-1", (INPUT_CANDIDATE_CONTRACT,)),
                                  "nymph_toolkit.adapters.input_candidate:factory", config, Placement.LOCAL)
            group.register_module(ModuleSpec(_REQUESTER, ModuleKind.SUBSYSTEM, ()),
                                  ModuleAdvertisement(_REQUESTER, "comparison-1", ()),
                                  f"{__name__}:requester_factory", {}, Placement.LOCAL)
            schedule = _plan()
            secrets.SystemRandom().shuffle(schedule)
            async with _running(Runtime(group), group) as link:
                for case, repeat in schedule:
                    identifier = secrets.token_hex(12)
                    supplied = _request(identifier, case)
                    start = time.perf_counter()
                    reason = None
                    try:
                        result = await link.acall("prepare", supplied, timeout=_TIMEOUT + 10)
                    except TimeoutError:
                        result = None
                        reason = "link_timeout"
                    row = {"provider": _PROVIDER, "case": case, "repeat": repeat, "id": identifier,
                           "seconds": round(time.perf_counter() - start, 6), "status": "processing_failure"}
                    if isinstance(result, dict) and result.get("status") == "ready":
                        content = result["record"]["content"]
                        if credential not in content:
                            row.update(status="ready", content=content)
                    if row["status"] == "processing_failure":
                        failure_code = result.get("code") if isinstance(result, dict) else None
                        if reason is not None:
                            row["failure_reason"] = reason
                        elif failure_code in ("external_processing_failed", "too_large"):
                            row["failure_reason"] = failure_code
                        else:
                            row["failure_reason"] = "unclassified"
                    rows.append(row)
                    _write(private, report)
        report["complete"] = True
    finally:
        _write(private, report)
        _write(directory / "review-blind.json", _blind(rows))


@asynccontextmanager
async def _running(runtime, group):
    await runtime.start()
    try:
        client = group.client(_REQUESTER)
        await client.bind(INPUT_CANDIDATE_KEY, _ADAPTER, timeout=15)
        link = await client.prepare(INPUT_CANDIDATE_KEY, timeout=15)
        try:
            yield link
        finally:
            await link.close()
    finally:
        await runtime.stop()


def _summarize(report, scores):
    models = report.get("models")
    if not isinstance(models, dict) or models.keys() != {_PROVIDER}:
        raise ValueError("Expected a Responses API run")
    rows = report["results"]
    if (report.get("format") != "ntk.input-ai-comparison.v1" or report.get("complete") is not True
            or Counter((row["case"], row["repeat"]) for row in rows) != Counter(_plan())
            or len({row["id"] for row in rows}) != len(rows)
            or any(row["provider"] != _PROVIDER or row["status"] not in ("ready", "processing_failure")
                   for row in rows)):
        raise ValueError("A complete run with one result per planned attempt is required")
    ready = {row["id"] for row in rows if row["status"] == "ready"}
    if not isinstance(scores, dict) or scores.keys() != ready:
        raise ValueError("Submit exactly one score for every ready result")
    counts = {"attempts": len(rows), "passed": 0, "critical_errors": 0, "processing_failures": 0}
    for row in rows:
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
    durations = [row["seconds"] for row in rows]
    provider = dict(counts, model=models[_PROVIDER], median_seconds=median(durations), max_seconds=max(durations))
    return {"comparison_complete": False, "operation": report["operation"],
            "timeout_seconds": report["timeout_seconds"], "configuration_version": report["configuration_version"],
            "providers": {_PROVIDER: provider}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("cases", help="Display the synthetic documents and scoring criteria without sending")
    live = sub.add_parser("collect", help="Run the explicitly authorized synthetic comparison")
    live.add_argument("--confirm-synthetic-send", action="store_true")
    live.add_argument("--provider", choices=(_PROVIDER,), default=_PROVIDER)
    live.add_argument("--responses-model", required=True)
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
        credential = lookup_secret(default_file(), _API_KEY)
        if credential is None:
            parser.error(f"configure {_API_KEY} before collecting")
        asyncio.run(_collect(args.output, args.responses_model, credential))


if __name__ == "__main__":
    main()

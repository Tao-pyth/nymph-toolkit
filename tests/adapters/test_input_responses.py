"""Offline checks for the bounded, non-storing Responses API request."""

# SPDX-License-Identifier: Apache-2.0
import asyncio
from contextlib import asynccontextmanager
import json
import unittest
from unittest.mock import patch

from nymph_toolkit.adapters.input_candidate._responses import prepare_with_responses
from nymph_toolkit.adapters.input_candidate import _structured as settings_output


class _Transport:
    def __init__(self, body):
        self.body = body
        self.headers = {}
        self.calls = []
        self.released = []
        self.reading = asyncio.Event()

    @asynccontextmanager
    async def client(self, **options):
        self.options = options
        try:
            yield self
        finally:
            self.released.append("client")

    @asynccontextmanager
    async def stream(self, method, url, **message):
        self.calls.append((method, url, message))
        try:
            yield self
        finally:
            self.released.append("response")

    def raise_for_status(self):
        pass

    async def aiter_raw(self, *, chunk_size):
        self.reading.set()
        if self.body is None:
            await asyncio.Event().wait()
        for offset in range(0, len(self.body), chunk_size):
            yield self.body[offset:offset + chunk_size]


def _body(text, *, status="completed", part="output_text"):
    data = {"status": status, "output": [
        {"type": "reasoning"},
        {"type": "message", "role": "assistant", "status": "completed",
         "content": [{"type": part, "text": text}]},
    ]}
    return json.dumps(data).encode()


def _structured(*settings, content="", notes=()):
    return {"content": content, "kind": None, "source_kind": None, "settings": list(settings), "notes": list(notes)}


def _setting(name, version, conditions, *values, priority=None):
    return {"name": name, "version": version, "conditions": conditions, "values": list(values), "priority": priority}


def _claim(value, source, quote, *, kind="number"):
    return {"value": value, "source": source, "quote": quote, "value_kind": kind}


class ResponsesTransportTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, transport, operation="extract", *, content="Synthetic input"):
        return await prepare_with_responses(key="dummy-key", model_id="test-model", operation=operation,
                                            content=content, client_factory=transport.client)

    async def candidate(self, original, *settings, notes=()):
        transport = _Transport(_body(json.dumps(_structured(*settings, notes=notes))))
        result = await self.request(transport, content=original)
        self.assertEqual(len(transport.calls), 1)
        return result["content"]

    async def test_uses_one_non_storing_request_with_strict_output(self):
        candidate = {"content": "result", "kind": None, "source_kind": None}
        transport = _Transport(_body(json.dumps(_structured(content="result"))))
        self.assertEqual(await self.request(transport), candidate)
        self.assertEqual(transport.options, {"timeout": None, "trust_env": False, "follow_redirects": False})
        self.assertEqual(len(transport.calls), 1)
        method, url, message = transport.calls[0]
        self.assertEqual((method, url), ("POST", "https://api.openai.com/v1/responses"))
        self.assertEqual(message["headers"]["Authorization"], "Bearer dummy-key")
        request = message["json"]
        self.assertEqual(request["input"], "Synthetic input")
        self.assertEqual(request["model"], "test-model")
        self.assertEqual(request["tools"], [])
        self.assertFalse(request["store"])
        self.assertFalse(request["stream"])
        self.assertTrue(request["text"]["format"]["strict"])
        schema = request["text"]["format"]["schema"]
        self.assertEqual(set(schema["required"]), {"content", "kind", "source_kind", "settings", "notes"})
        self.assertFalse(schema["additionalProperties"])
        self.assertNotIn("dummy-key", repr(request))
        self.assertEqual(transport.released, ["response", "client"])

    async def test_both_operations_request_scoped_claims_and_evidence(self):
        for operation in ("extract", "summarize"):
            with self.subTest(operation=operation):
                transport = _Transport(_body(json.dumps(_structured(content="result"))))
                await self.request(transport, operation)
                instructions = transport.calls[0][2]["json"]["instructions"]
                self.assertIn("list every source and value together", instructions)
                self.assertIn("An explicit exception or a different version or profile has its own scope", instructions)
                self.assertIn("Copy the name, version, conditions, value, and source label verbatim", instructions)
                self.assertIn("copy a contiguous quote", instructions)
                self.assertIn("Set priority only when the input explicitly names a preferred source", instructions)
                self.assertEqual(transport.calls[0][2]["json"]["input"], "Synthetic input")

    async def test_same_scope_main_text_and_example_conflict_across_entries(self):
        first, second = "本文では burst は48件です。", "付属例では burst は72件です。"
        original = f"両方とも版4.6の保守構成で予備回線を使用します。{first}{second}"
        content = await self.candidate(
            original,
            _setting("burst", "版4.6", ["保守構成", "予備回線"], _claim("48件", "本文", first)),
            _setting("burst", "4.6", ["予備回線", "保守構成"], _claim("72件", "付属例", second, kind="text")),
        )
        self.assertIn("版4.6・保守構成・予備回線", content)
        self.assertIn("本文のburst は 48件", content)
        self.assertIn("付属例のburst は 72件", content)
        self.assertIn("同じ適用条件で burst の値が矛盾しており、確定値は判断できません。", content)

    async def test_default_version_ranges_and_migration_exception_stay_distinct(self):
        normal = "版4.0未満は7秒、版4.0以降の標準構成では9秒です。"
        exception = "版3.xから移行した構成で retain_legacy が true の場合のみ、版4.0でも25秒です。"
        priority = "明示設定がある場合は、明示値を優先します。"
        content = await self.candidate(
            f"timeout は次のとおりです。{normal}{exception}{priority}",
            _setting("timeout", "版4.0未満", [], _claim("7秒", None, normal)),
            _setting("timeout", "版4.0以降", ["標準構成"], _claim("9秒", None, normal)),
            _setting("timeout", "版4.0", ["版3.xから移行した構成", "retain_legacy が true の場合のみ"],
                     _claim("25秒", None, exception)),
            notes=[priority],
        )
        self.assertIn("版4.0未満。timeout は 7秒", content)
        self.assertIn("版4.0以降・標準構成。timeout は 9秒", content)
        self.assertIn("版4.0・版3.xから移行した構成・retain_legacy が true の場合のみ。timeout は 25秒", content)
        self.assertIn(priority, content)
        self.assertNotIn("矛盾", content)

    async def test_unknown_version_and_scope_need_review(self):
        first, second = "本文では retry_limit が6回です。", "付録には retry_limit は8回とあります。"
        content = await self.candidate(
            f"適用する版と条件は不明です。{first}{second}",
            _setting("retry_limit", None, None, _claim("6回", "本文", first), _claim("8回", "付録", second)),
        )
        self.assertIn("版は特定できません", content)
        self.assertIn("適用条件は要確認", content)
        self.assertIn("retry_limit の値と適用条件は要確認です。", content)
        self.assertNotIn("矛盾", content)

    async def test_explicit_source_priority_keeps_both_values_and_the_rule(self):
        first, second = "本文の heartbeat は5秒です。", "表Aの heartbeat は7秒です。"
        rule = "不一致時は表Aを優先します。"
        content = await self.candidate(
            f"どちらも版5.3の反復構成です。{first}{second}{rule}",
            _setting("heartbeat", "版5.3", ["反復構成"], _claim("5秒", "本文", first),
                     _claim("7秒", "表A", second), priority={"source": "表A", "quote": rule}),
        )
        self.assertIn("本文のheartbeat は 5秒", content)
        self.assertIn("表Aのheartbeat は 7秒", content)
        self.assertIn(rule, content)
        self.assertNotIn("確定値は判断できません", content)

    async def test_rejects_unsupported_claims_or_invalid_structure(self):
        statement = "The retry_limit is 19 seconds."
        group = _setting("retry_limit", None, [], _claim("9 seconds", None, statement))
        invalid = (
            group,
            _setting("retry_limit", "v2", [], _claim("19 seconds", None, statement)),
            {key: value for key, value in group.items() if key != "version"},
            _setting("retry_limit", None, [], _claim("19 seconds", None, statement),
                     priority={"source": "retry_limit", "quote": statement}),
        )
        for setting in invalid:
            with self.subTest(setting=setting), self.assertRaises(ValueError):
                await self.candidate(statement, setting)

    async def test_compares_numeric_values_only_with_matching_units(self):
        original = "The references for version 3 say quota is 1 MB, 1.0 MB and 1024 KB."
        first = _setting("quota", "version 3", [], _claim("1 MB", None, "1 MB"),
                         _claim("1.0 MB", None, "1.0 MB"))
        self.assertNotIn("need review", await self.candidate(original, first))
        other = _setting("quota", "version 3", [], _claim("1024 KB", None, "1024 KB"))
        content = await self.candidate(original, first, other)
        self.assertIn("need review", content)
        self.assertNotIn("conflict", content)

    async def test_recovers_original_layout_and_keeps_complete_rate(self):
        original = "破面測定の speed は 毎秒 14 件。  校正構成では毎秒2件です。"
        content = await self.candidate(
            original,
            _setting("speed", None, [], _claim("毎秒14件", None, "破面測定のspeedは毎秒14件。")),
            _setting("speed", None, ["校正構成"], _claim("毎秒2件", None, "校正構成では毎秒2件")),
        )
        self.assertIn("speed は 毎秒 14 件", content)
        self.assertIn("校正構成。speed は 毎秒2件", content)
        self.assertNotIn("矛盾", content)

    async def test_rejects_partial_tokens(self):
        original = "Handbook: limit is 1,012 MB and status is trueish. Example: limit is 2 000 MB."
        invalid = (
            ("limit", _claim("012 MB", "Handbook", "Handbook: limit is 1,012 MB")),
            ("status", _claim("true", None, "status is trueish", kind="literal")),
            ("limit", _claim("2000 MB", "Example", "Example: limit is 2000 MB")),
        )
        for name, claim in invalid:
            with self.subTest(name=name, claim=claim), self.assertRaises(ValueError):
                await self.candidate(original, _setting(name, None, [], claim))

    async def test_recovers_source_in_the_same_clause_and_marks_unverified_label(self):
        original = "Version 3. Table A allows 4 MB, Table B allows 8 MB. The setting name is quota."
        content = await self.candidate(
            original,
            _setting("quota", "Version 3", [], _claim("4 MB", "Table A", "allows 4 MB"),
                     _claim("8 MB", "Table A", "Table B allows 8 MB")),
        )
        self.assertIn("quota (Table A) is 4 MB", content)
        self.assertIn("quota is 8 MB", content)
        self.assertNotIn("quota (Table A) is 8 MB", content)
        self.assertIn("source labels could not be verified", content)

    async def test_repeated_claim_at_one_location_uses_its_grounded_scope(self):
        regular = "版5.0の工場構成では delay は4分です。"
        upgrade = "移設済みで保護機能が有効のときだけ、版5.0でも delay は8分です。"
        same_value_elsewhere = "別測定の工場構成で delay は8分です。"
        regular_value = _claim("4分", None, regular)
        upgraded_value = _claim("8分", None, upgrade)
        regular_group = _setting("delay", "5.0", ["工場構成"], regular_value, upgraded_value)
        upgrade_group = _setting("delay", "版5.0", ["移設済み", "保護機能が有効"], upgraded_value)
        content = await self.candidate(regular + upgrade, regular_group, upgrade_group)
        self.assertIn("工場構成。delay は 4分", content)
        self.assertIn("移設済み・保護機能が有効。delay は 8分", content)
        self.assertNotIn("工場構成。delay は 8分", content)

        regular_group["values"].append(_claim("8分", None, same_value_elsewhere))
        content = await self.candidate(regular + upgrade + same_value_elsewhere, regular_group, upgrade_group)
        self.assertIn("工場構成。delay は 8分", content)

    async def test_identical_short_quotes_at_different_locations_keep_both_scopes(self):
        original = "Version 3. Factory mode quota is 4 MB. Recovery mode quota is 4 MB."
        claim = _claim("4 MB", None, "quota is 4 MB")
        content = await self.candidate(
            original,
            _setting("quota", "Version 3", ["Factory mode"], claim),
            _setting("quota", "Version 3", ["Recovery mode"], claim),
        )
        self.assertIn("Factory mode. quota is 4 MB", content)
        self.assertIn("Recovery mode. quota is 4 MB", content)

    async def test_nonexclusive_claim_can_apply_to_an_inheriting_scope(self):
        original = ("Version 3. Recovery mode inherits the Factory mode quota. In Factory mode the quota is 4 MB; "
                    "diagnostics run only when a debugger is attached.")
        claim = _claim("4 MB", None, "the quota is 4 MB")
        content = await self.candidate(
            original,
            _setting("quota", "Version 3", ["Factory mode"], claim),
            _setting("quota", "Version 3", ["Recovery mode"], claim),
        )
        self.assertIn("Factory mode. quota is 4 MB", content)
        self.assertIn("Recovery mode. quota is 4 MB", content)

    async def test_unsupported_supplement_does_not_discard_grounded_claim(self):
        original = "The default quota is 1 MB. An explicit value takes precedence."
        content = await self.candidate(
            original,
            _setting("quota", None, [], _claim("1 MB", None, "The default quota is 1 MB")),
            notes=["Explicit values are not allowed.", "An explicit value takes precedence."],
        )
        self.assertIn("quota is 1 MB", content)
        self.assertIn("An explicit value takes precedence.", content)
        self.assertIn("supplemental details could not be verified", content)
        self.assertNotIn("Explicit values are not allowed.", content)

    async def test_source_statement_preserves_a_condition_omitted_by_extraction(self):
        normal = "版7.2の電池保全構成では wait_time は6分です。"
        exception = "外部電源を使用している場合のみ、版7.2の wait_time は18分です。"
        for omitted in ([], None):
            with self.subTest(conditions=omitted):
                content = await self.candidate(
                    normal + exception,
                    _setting("wait_time", "7.2", omitted, _claim("6分", None, "wait_time は6分")),
                    _setting("wait_time", "7.2", ["外部電源を使用している場合のみ"], _claim("18分", None, exception)),
                )
                self.assertIn(normal, content)
                self.assertIn("外部電源を使用している場合のみ。wait_time は 18分", content)
                self.assertNotIn("版7.2。wait_time は 6分", content)
                self.assertNotIn("矛盾", content)

    async def test_profile_name_does_not_establish_a_version_or_merge_the_defaults(self):
        regular = "常時モードの period は13秒。"
        test_mode = "点検モードは5秒。"
        default = "どちらのモードも period の指定を省略すると19秒を使う。"
        default_claim = _claim("19秒", None, default)
        content = await self.candidate(
            regular + test_mode + default,
            _setting("period", "常時モード", [], _claim("13秒", None, regular), default_claim),
            _setting("period", "点検モード", [], _claim("5秒", None, test_mode), default_claim),
        )
        for statement in (regular, test_mode, default, "版は特定できません"):
            self.assertIn(statement, content)
        self.assertNotIn("矛盾", content)

    async def test_retains_source_statement_when_source_label_was_omitted(self):
        main = "ガイド本文では、版6.0の保全モードの period は13秒です。"
        example = "付属例では、同じ版6.0の保全モードの period は19秒です。"
        content = await self.candidate(
            main + example,
            _setting("period", "版6.0", ["保全モード"], _claim("13秒", None, "period は13秒"),
                     _claim("19秒", "付属例", example)),
        )
        self.assertIn(main, content)
        self.assertIn("付属例のperiod は 19秒", content)
        self.assertIn("矛盾", content)

    async def test_looks_for_the_value_just_outside_a_quote_within_the_same_clause(self):
        original = "Version 3. Table A lists quota as 4 MB, Table B lists quota as 8 MB."
        content = await self.candidate(
            original,
            _setting("quota", "Version 3", [], _claim("4 MB", "Table A", "Table A lists quota"),
                     _claim("8 MB", "Table B", "Table B lists quota")),
        )
        self.assertIn("quota (Table A) is 4 MB", content)
        self.assertIn("quota (Table B) is 8 MB", content)
        self.assertIn("conflict under the same conditions", content)
        with self.assertRaises(ValueError):
            await self.candidate(
                original, _setting("quota", "Version 3", [], _claim("4 MB", "Table B", "Table B lists quota")),
            )
        with self.assertRaises(ValueError):
            await self.candidate(
                "Version 3. Table A lists quota and identifies burst as 8 MB.",
                _setting("quota", "Version 3", [], _claim("8 MB", "Table A", "Table A lists quota")),
            )

    async def test_missing_version_indications_do_not_become_versions(self):
        original = ("Version unknown. The version is not specified. Release notes. "
                    "The version is stable under load. Limit is 7.")
        for version in ("Version unknown", "not specified", "Release notes", "stable under load"):
            with self.subTest(version=version):
                content = await self.candidate(
                    original, _setting("Limit", version, [], _claim("7", None, "Limit is 7")),
                )
                self.assertIn("The version could not be verified", content)
                self.assertIn("Limit is 7.", content)

    async def test_preserves_an_explicit_version_range(self):
        original = "Version 3.4 or later uses a quota of 7 MB."
        content = await self.candidate(
            original, _setting("quota", "3.4 or later", [], _claim("7 MB", None, "quota of 7 MB")),
        )
        self.assertIn("Version 3.4 or later", content)
        self.assertNotIn("version could not be verified", content)

    async def test_quantity_immediately_after_named_source_and_scope_clause(self):
        original = "版5.4。表Aは duty を6秒、表Bは同じ条件で8秒とする。"
        content = await self.candidate(
            original,
            _setting("duty", "版5.4", [], _claim("6秒", "表A", "表Aは duty"),
                     _claim("8秒", "表B", "表Bは同じ条件")),
        )
        self.assertIn("表Aのduty は 6秒", content)
        self.assertIn("表Bのduty は 8秒", content)
        self.assertIn("矛盾", content)

    async def test_explicit_numeric_looking_literals_are_compared_as_tokens(self):
        original = "Version 3 reports profile 01 in the handbook and profile 1 in the example."
        content = await self.candidate(
            original,
            _setting("profile", "Version 3", [],
                     _claim("01", "handbook", "profile 01 in the handbook", kind="literal"),
                     _claim("1", "example", "profile 1 in the example", kind="literal")),
        )
        self.assertIn("profile (handbook) is 01", content)
        self.assertIn("profile (example) is 1", content)
        self.assertIn("conflict under the same conditions", content)

    async def test_layout_is_computed_once_for_multiple_unverified_supplements(self):
        original = "Version 3. The default quota is 1 MB. An explicit value takes precedence."
        with patch.object(settings_output, "_layout", wraps=settings_output._layout) as layout:
            await self.candidate(
                original, _setting("quota", "Version 3", [], _claim("1 MB", None, "The default quota is 1 MB")),
                notes=["Only explicit values are allowed.", "Use 2 MB by default.", "Quotas are unavailable."],
            )
        self.assertEqual([call.args[0] for call in layout.call_args_list].count(original), 1)

    async def test_rejects_incomplete_refused_duplicate_and_oversize_output(self):
        for body in (_body("{}", status="incomplete"), _body("{}", part="refusal"),
                     _body('{"content":"a","content":"b"}'), b" " * (128 * 1024 + 1)):
            with self.subTest(length=len(body)):
                transport = _Transport(body)
                with self.assertRaises(ValueError):
                    await self.request(transport)
                self.assertEqual(len(transport.calls), 1)
                self.assertEqual(transport.released, ["response", "client"])

    async def test_cancellation_closes_the_response_and_client(self):
        transport = _Transport(None)
        request = asyncio.create_task(self.request(transport))
        await asyncio.wait_for(transport.reading.wait(), 1)
        request.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await request
        self.assertEqual(transport.released, ["response", "client"])

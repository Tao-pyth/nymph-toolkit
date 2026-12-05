"""Check source evidence and format setting claims from a structured response."""

# SPDX-License-Identifier: Apache-2.0
from bisect import bisect_right
from decimal import Decimal, InvalidOperation
import re
import unicodedata

from nymph_toolkit.adapter_support import memory_record_labels

_LABELS = memory_record_labels()


def _object(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


_TEXT = {"type": "string"}
_OPTIONAL_TEXT = {"type": ["string", "null"]}
_VALUE_KINDS = ("number", "literal", "text")
_VALUE = _object({
    "value": _TEXT, "value_kind": {"type": "string", "enum": list(_VALUE_KINDS)},
    "source": _OPTIONAL_TEXT, "quote": _TEXT,
})
_PRIORITY = _object({"source": _TEXT, "quote": _TEXT})
_SETTING = _object({
    "name": _TEXT, "version": _OPTIONAL_TEXT, "conditions": {"type": ["array", "null"], "items": _TEXT},
    "values": {"type": "array", "items": _VALUE}, "priority": {"anyOf": [_PRIORITY, {"type": "null"}]},
})
OUTPUT_SCHEMA = _object({
    "content": _TEXT,
    "kind": {"type": ["string", "null"], "enum": [*sorted(_LABELS["kind"]), None]},
    "source_kind": {"type": ["string", "null"], "enum": [*sorted(_LABELS["source_kind"]), None]},
    "settings": {"type": "array", "items": _SETTING},
    "notes": {"type": "array", "items": _TEXT},
})

_NUMBER = re.compile(r"(?<![A-Za-z0-9_])[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
                     r"(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_JAPANESE = re.compile(r"[\u3041-\u3096\u30a1-\u30fa]")
_CJK = re.compile(r"[\u3000-\u30ff\u3400-\u9fff]")
_LAYOUT = re.compile(r"\s+|\S")
_VERSION_PREFIX = re.compile(r"^(?:版\s*|バージョン\s*|version\s+|release\s+|v)(?=[0-9])", re.I)
_VERSION_CONTEXT = r"(?:版|バージョン|\bversion\b|\brelease\b)\s*(?:[:：=はが]\s*|is\s+)?"
_VERSION_LABEL = re.compile(r"^(?:" + _VERSION_CONTEXT + r"|v(?=[0-9]))", re.I)
_VERSION_TOKEN = (r"(?:(?=[A-Za-z0-9._+]*[0-9])[A-Za-z0-9][A-Za-z0-9._+]*(?:-[A-Za-z]+[A-Za-z0-9.]*)?"
                  r"|alpha|beta|rc|preview|stable|lts|“[^”]+”|「[^」]+」|\"[^\"]+\")")
_VERSION_ID = re.compile(
    _VERSION_TOKEN + r"(?:\s*(?:未満|以下|以上|以降|以前|以後|より前|より後|\bor\s+(?:earlier|later)\b)"
    r"|\s*(?:[-–—〜～]|から|\bto\b|\bthrough\b)\s*" + _VERSION_TOKEN + r"(?:\s*まで)?)?", re.I,
)
_SENTENCE_END = re.compile(r"[。！？；;\r\n]|[.!?](?=\s|$)")
_CLAUSE_END = re.compile(_SENTENCE_END.pattern + r"|、|,(?![0-9])")
_EXCLUSIVE_SCOPE = re.compile(r"(?:場合|とき|時|構成|条件)に?(?:のみ|だけ)|\bonly\s+(?:if|when|in|for|under)\b", re.I)
_AMOUNT_LINK = re.compile(r"\s*(?:[:=：＝]|as|is|of|in|は|を|が|で)?\s*", re.I)


class StructuredOutputError(ValueError):
    """An invalid response with a fixed diagnostic category for offline review."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _check_object(value, schema):
    if type(value) is not dict or value.keys() != schema["properties"].keys():
        raise StructuredOutputError("shape")


def _layout(text):
    compact = []
    offsets = []
    for part in _LAYOUT.finditer(text):
        start, end = part.span()
        char = part.group()
        if char.isspace():
            before, after = text[start - 1:start] if start else "", text[end:end + 1]
            if _CJK.fullmatch(before) or _CJK.fullmatch(after):
                continue
            char = " "
        compact.append(char)
        offsets.append((start, end))
    return "".join(compact), offsets


def _inside_token(text, index):
    before, after = text[index - 1:index] if index else "", text[index:index + 1]
    if before and after and all(c.isascii() and (c.isalnum() or c == "_") for c in (before, after)):
        return True
    if before in ("+", "-") and after.isdigit():
        return True
    if before in (".", ",") and index >= 2 and text[index - 2].isdigit() and after.isdigit():
        return True
    return before.isdigit() and after in (".", ",") and text[index + 1:index + 2].isdigit()


def _span(text, excerpt, bounded):
    start = text.find(excerpt)
    while start != -1:
        end = start + len(excerpt)
        if not bounded or not (_inside_token(text, start) or _inside_token(text, end)):
            return start, end
        start = text.find(excerpt, start + 1)
    return None


class _Evidence:
    def __init__(self, text):
        self.text = text
        self.compact = None
        self.clause_bounds = None
        self.statement_bounds = None

    def find(self, value, *, bounded=False):
        if type(value) is not str or not (value := value.strip()):
            return None
        match = _span(self.text, value, bounded)
        if match:
            return self.text[match[0]:match[1]]
        # Tolerate layout differences while returning the original contiguous span.
        if self.compact is None:
            self.compact = _layout(self.text)
        compact, offsets = self.compact
        excerpt, _ = _layout(value)
        match = _span(compact, excerpt, bounded)
        if match:
            return self.text[offsets[match[0]][0]:offsets[match[1] - 1][1]]
        return None

    def excerpt(self, value, code, *, bounded=False):
        match = self.find(value, bounded=bounded)
        if match is None:
            raise StructuredOutputError(code)
        return match

    def optional(self, value, code):
        return None if value is None else self.excerpt(value, code)

    def clause(self, offset):
        if self.clause_bounds is None:
            self.clause_bounds = _boundaries(self.text, _CLAUSE_END)
        return _Evidence(_part(self.text, self.clause_bounds, offset))

    def statement(self, offset):
        if self.statement_bounds is None:
            self.statement_bounds = _boundaries(self.text, _SENTENCE_END)
        return _part(self.text, self.statement_bounds, offset).strip()


def _boundaries(text, separator):
    return [0, *(match.end() for match in separator.finditer(text)), len(text)]


def _part(text, boundaries, offset):
    start = bisect_right(boundaries, offset) - 1
    return text[boundaries[start]:boundaries[start + 1]]


def _normalize(value):
    return " ".join(unicodedata.normalize("NFC", value).split())


def _comparison(value, kind):
    leading_number = _NUMBER.match(value)
    # Keep a bare explicit token such as a zero-padded ID as a literal.
    unit = value[leading_number.end():] if leading_number else ""
    evident_unit = unit and (unit[0].isspace() or unit[0] in "%°" or _CJK.match(unit))
    if kind == "number" or (leading_number and (kind != "literal" or evident_unit)):
        parts = list(_NUMBER.finditer(value))
        if len(parts) == 1:
            number, = parts
            before, after = value[:number.start()], value[number.end():]
            try:
                magnitude = Decimal(number.group().replace(",", ""))
            except InvalidOperation:
                pass
            else:
                return "number", (_normalize(before), _normalize(after)), magnitude
        kind = "text"
    return kind, None, _normalize(value)


def _read_version(value, original):
    if value is None:
        return None, False
    version = original.excerpt(value, "scope_version", bounded=True)
    label = _VERSION_LABEL.match(version)
    if label:
        return (version, False) if _VERSION_ID.fullmatch(version[label.end():]) else (None, True)
    if re.fullmatch(r"[0-9A-Za-z._-]+(?:年)?版", version):
        return version, False
    if not _VERSION_ID.fullmatch(version):
        return None, True
    literal = re.escape(version)
    if re.search(_VERSION_CONTEXT + literal + r"(?![A-Za-z0-9_]|\.[0-9])", original.text, re.I):
        return version, False
    if re.search(literal + r"\s*版(?![0-9])", original.text):
        return version, False
    return None, True


def _adjacent_amount(clause, quote, proposed):
    value = clause.find(proposed, bounded=True)
    if value is None:
        return None
    quote_start = clause.text.find(quote)
    if quote_start < 0:
        return None
    quote_end = quote_start + len(quote)
    start, end = _span(clause.text, value, True)
    if quote_end <= start:
        link = clause.text[quote_end:start]
    elif end <= quote_start:
        link = clause.text[end:quote_start]
    else:
        link = ""
    if _AMOUNT_LINK.fullmatch(link) is None:
        return None
    amounts = [number for number in _NUMBER.finditer(clause.text)
               if (start <= number.start() < end or
                   number.start() < quote_start or number.end() > quote_end)]
    if len(amounts) != 1 or not start <= amounts[0].start() < end:
        return None
    return value


def _read_value(item, original, name):
    _check_object(item, _VALUE)
    label = item["source"]
    kind = item["value_kind"]
    if kind not in _VALUE_KINDS or (label is not None and type(label) is not str):
        raise StructuredOutputError("shape")
    quote = _Evidence(original.excerpt(item["quote"], "claim_quote"))
    value = quote.find(item["value"], bounded=True)
    quote_start = original.text.index(quote.text)
    distinct_quote = original.text.find(quote.text, quote_start + 1) == -1
    if value is None and distinct_quote:
        if quote.find(name, bounded=True) or quote.find(label, bounded=True):
            clause = original.clause(quote_start)
            value = _adjacent_amount(clause, quote.text, item["value"])
            if value is not None:
                quote = clause
                quote_start = original.text.index(quote.text)
                distinct_quote = original.text.find(quote.text, quote_start + 1) == -1
    if value is None:
        raise StructuredOutputError("claim_value")
    start, _ = _span(quote.text, value, True)
    distinct_value = quote.text.find(value, start + 1) == -1
    offset = quote_start + start if distinct_quote and distinct_value else None
    source = quote.find(label, bounded=True)
    if label and source is None and offset is not None:
        source = original.clause(offset).find(label, bounded=True)
    return (value, source), _comparison(value, kind), offset, label is not None and source is None


def _resolve_repeated_claims(groups, locations, original):
    if not any(offset is not None and len(placements) > 1 for (_, offset), placements in locations.items()):
        return
    disputed = set()
    corroborated = set()
    for (_, offset), placements in locations.items():
        supported = set()
        if offset is not None and len(placements) > 1:
            sentence = original.statement(offset)
            if _EXCLUSIVE_SCOPE.search(sentence):
                supported = {key for key in placements
                             if key[2] and all(c in sentence for c in groups[key]["conditions"])}
        for key, values in placements.items():
            group = groups[key]
            target = disputed if (len(placements) > 1 and len(supported) == 1 and key not in supported
                                  and group["conditions"] and not group["priorities"]) else corroborated
            target.update((key, value) for value in values)
    for key, value in disputed - corroborated:
        groups[key]["values"].pop(value, None)


def _read_settings(items, original):
    groups = {}
    locations = {}
    for item in items:
        _check_object(item, _SETTING)
        name = original.excerpt(item["name"], "scope_name")
        version, unverified_version = _read_version(item["version"], original)
        conditions = item["conditions"]
        if conditions is not None:
            if type(conditions) is not list:
                raise StructuredOutputError("shape")
            conditions = tuple(original.excerpt(condition, "scope_condition") for condition in conditions)
        key = (_normalize(name), _VERSION_PREFIX.sub("", _normalize(version)) if version is not None else None,
               frozenset(_normalize(condition) for condition in conditions) if conditions is not None else None)
        if type(item["values"]) is not list or not item["values"]:
            raise StructuredOutputError("setting_values")
        group = groups.setdefault(key, {"name": name, "version": version, "conditions": conditions,
                                        "values": {}, "positions": {}, "priorities": {},
                                        "unverified_source": False, "unverified_version": False})
        group["unverified_version"] |= unverified_version
        for value in item["values"]:
            display, comparison, offset, unverified_source = _read_value(value, original, name)
            if group["values"].setdefault(display, comparison) != comparison:
                raise StructuredOutputError("value_kind_conflict")
            locations.setdefault((key[:2], offset), {}).setdefault(key, set()).add(display)
            group["positions"].setdefault(display, set()).add(offset)
            group["unverified_source"] |= unverified_source
        if item["priority"] is not None:
            priority = item["priority"]
            _check_object(priority, _PRIORITY)
            quote = original.excerpt(priority["quote"], "priority_quote")
            preferred = _Evidence(quote).excerpt(priority["source"], "priority_source")
            group["priorities"].setdefault(preferred, {})[quote] = None
    _resolve_repeated_claims(groups, locations, original)
    return (group for group in groups.values() if group["values"])


def _render_group(group, japanese, original):
    name, version, conditions = group["name"], group["version"], group["conditions"]
    values, priorities = group["values"], group["priorities"]
    if japanese and version and version[0].isdigit():
        version = f"版{version}"
    scope = [version or ("版は特定できません" if japanese else "version unspecified")]
    if conditions is None:
        scope.append("適用条件は要確認" if japanese else "applicability needs review")
    else:
        scope.extend(conditions)
    qualifier = "・".join(scope) if japanese else ", ".join(scope)
    lines = []
    if group["unverified_version"]:
        lines.append("版は特定できません。" if japanese else "The version could not be verified.")
    for value, source in values:
        original_scope = group["unverified_version"] or (
            version is not None and ((not conditions and len(values) == 1) or (len(values) > 1 and source is None))
        )
        if original_scope:
            positions = group["positions"].get((value, source), ())
            if len(positions) == 1 and None not in positions:
                statement = original.statement(next(iter(positions)))
                if group["unverified_version"]:
                    if name not in statement:
                        statement = f"{name} の原文「{statement}」" if japanese else f"{name}. Source: “{statement}”"
                    lines.append(statement)
                    continue
                if name in statement and (source is None or source in statement):
                    # Preserve an explicit condition in the source even if it was omitted from the fields.
                    if conditions is None or group["version"] not in statement:
                        statement = (f"{qualifier}。原文「{statement}」" if japanese else
                                     f"{qualifier}. Source: “{statement}”")
                    lines.append(statement)
                    continue
        if group["unverified_version"]:
            lines.append(f"{name} の記載値は {value}。適用条件は原文を確認してください。" if japanese else
                         f"{name} is recorded as {value}. Check the original for its applicability.")
            continue
        if japanese:
            origin = f"{source}の" if source else ""
            lines.append(f"{qualifier}。{origin}{name} は {value}。")
        else:
            origin = f" ({source})" if source else ""
            lines.append(f"{qualifier}. {name}{origin} is {value}.")
    for source, quotes in priorities.items():
        if not any(origin == source for _, origin in values):
            raise StructuredOutputError("priority_source")
        label = "原文の優先規則" if japanese else "Stated priority"
        lines.extend(f"{label} — {quote}" for quote in quotes)
    alternatives = set(values.values())
    if len(alternatives) < 2:
        return lines
    formats = {(kind, unit) for kind, unit, _ in alternatives}
    comparable = len(formats) == 1 and next(iter(formats))[0] in ("number", "literal")
    if version is not None and conditions is not None and comparable:
        if not priorities:
            lines.append(f"同じ適用条件で {name} の値が矛盾しており、確定値は判断できません。" if japanese else
                         f"The values for {name} conflict under the same conditions and cannot be resolved.")
            return lines
        preferred_values = {comparison for (_, source), comparison in values.items() if source in priorities}
        if len(priorities) == len(preferred_values) == 1:
            lines.append(f"同じ適用条件で {name} の値が異なります。原文の優先規則を確認してください。" if japanese else
                         f"The values for {name} differ under the same conditions. Check the quoted priority rule.")
            return lines
    lines.append(f"{name} の値と適用条件は要確認です。" if japanese else
                 f"The values and applicability of {name} need review.")
    return lines


def candidate_from_structure(result, original):
    _check_object(result, OUTPUT_SCHEMA)
    content, items, notes = result["content"], result["settings"], result["notes"]
    if type(content) is not str or type(items) is not list or type(notes) is not list:
        raise StructuredOutputError("shape")
    if items and content.strip():
        raise StructuredOutputError("mixed_content")
    lines = [content.strip()] if content.strip() else []
    japanese = bool(_JAPANESE.search(original))
    evidence = _Evidence(original)
    omitted_source = False
    for group in _read_settings(items, evidence):
        lines.extend(_render_group(group, japanese, evidence))
        omitted_source |= group["unverified_source"]
    omitted_note = False
    for note in notes:
        if type(note) is not str:
            raise StructuredOutputError("shape")
        excerpt = evidence.find(note)
        if excerpt is None:
            omitted_note = True
        elif excerpt not in lines:
            lines.append(excerpt)
    if not lines:
        raise StructuredOutputError("note_excerpt" if omitted_note else "empty_content")
    if omitted_note:
        lines.append("原文と照合できない補足があります。原文を確認してください。" if japanese else
                     "Some supplemental details could not be verified. Check the original text.")
    if omitted_source:
        lines.append("原文と照合できない記載箇所があります。原文を確認してください。" if japanese else
                     "Some source labels could not be verified. Check the original text.")
    return {"content": "\n".join(dict.fromkeys(lines)), "kind": result["kind"], "source_kind": result["source_kind"]}

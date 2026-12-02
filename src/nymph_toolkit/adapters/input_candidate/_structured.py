"""Check source evidence and format setting claims from a structured response."""

# SPDX-License-Identifier: Apache-2.0
from decimal import Decimal
import re
import unicodedata

from nymph_toolkit.contracts._memory_record import KINDS, SOURCES


def _object(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


_TEXT = {"type": "string"}
_OPTIONAL_TEXT = {"type": ["string", "null"]}
_VALUE_KINDS = ("number", "literal", "text")
_VALUE = _object({
    "value": _TEXT, "unit": _OPTIONAL_TEXT, "value_kind": {"type": "string", "enum": list(_VALUE_KINDS)},
    "source": _OPTIONAL_TEXT, "quote": _TEXT,
})
_PRIORITY = _object({"source": _TEXT, "quote": _TEXT})
_SETTING = _object({
    "name": _TEXT, "version": _OPTIONAL_TEXT, "conditions": {"type": ["array", "null"], "items": _TEXT},
    "values": {"type": "array", "items": _VALUE}, "priority": {"anyOf": [_PRIORITY, {"type": "null"}]},
})
OUTPUT_SCHEMA = _object({
    "content": _TEXT,
    "kind": {"type": ["string", "null"], "enum": [*sorted(KINDS), None]},
    "source_kind": {"type": ["string", "null"], "enum": [*sorted(SOURCES), None]},
    "settings": {"type": "array", "items": _SETTING},
    "notes": {"type": "array", "items": _TEXT},
})

_NUMBER = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")
_JAPANESE = re.compile(r"[\u3041-\u3096\u30a1-\u30fa]")


def _check_object(value, schema):
    if type(value) is not dict or value.keys() != schema["properties"].keys():
        raise ValueError("Unexpected structured output fields")


def _excerpt(value, source):
    if type(value) is not str or not value.strip() or value not in source:
        raise ValueError("Missing source evidence")
    return value.strip()


def _optional_excerpt(value, source):
    return None if value is None else _excerpt(value, source)


def _normalize(value):
    return " ".join(unicodedata.normalize("NFC", value).split())


def _read_value(item, original):
    _check_object(item, _VALUE)
    quote = _excerpt(item["quote"], original)
    value = _excerpt(item["value"], quote)
    unit = _optional_excerpt(item["unit"], quote)
    source = _optional_excerpt(item["source"], original)
    kind = item["value_kind"]
    if kind not in _VALUE_KINDS:
        raise ValueError("Unknown setting value kind")
    comparable = _normalize(value)
    if kind == "number":
        if not _NUMBER.fullmatch(comparable):
            raise ValueError("Invalid decimal setting value")
        unit_suffix = "" if unit is None else r"\s*" + re.escape(unit)
        if not re.search(r"(?<![\d.+-])" + re.escape(value) + r"(?![\d.])" + unit_suffix, quote):
            raise ValueError("Numeric value and unit are not supported by the quote")
        comparable = Decimal(comparable)
    elif kind == "literal" and unit is not None:
        raise ValueError("Unexpected unit on a literal setting value")
    return (value, unit, source), (kind, _normalize(unit) if unit is not None else None, comparable)


def _read_settings(items, original):
    groups = {}
    for item in items:
        _check_object(item, _SETTING)
        name = _excerpt(item["name"], original)
        version = _optional_excerpt(item["version"], original)
        conditions = item["conditions"]
        if conditions is not None:
            if type(conditions) is not list:
                raise ValueError("Invalid setting conditions")
            conditions = tuple(_excerpt(condition, original) for condition in conditions)
        key = (_normalize(name), _normalize(version) if version is not None else None,
               tuple(sorted({_normalize(condition) for condition in conditions})) if conditions is not None else None)
        if type(item["values"]) is not list or not item["values"]:
            raise ValueError("Setting requires at least one value")
        group = groups.setdefault(key, {"name": name, "version": version, "conditions": conditions,
                                        "values": {}, "priorities": {}})
        for value in item["values"]:
            display, comparison = _read_value(value, original)
            if group["values"].setdefault(display, comparison) != comparison:
                raise ValueError("Conflicting value types for the same source claim")
        if item["priority"] is not None:
            priority = item["priority"]
            _check_object(priority, _PRIORITY)
            quote = _excerpt(priority["quote"], original)
            preferred = _excerpt(priority["source"], quote)
            group["priorities"].setdefault(preferred, {})[quote] = None
    return groups.values()


def _render_group(group, japanese):
    name, version, conditions = group["name"], group["version"], group["conditions"]
    values, priorities = group["values"], group["priorities"]
    scope = [version or ("版は特定できません" if japanese else "version unspecified")]
    if conditions is None:
        scope.append("適用条件は要確認" if japanese else "applicability needs review")
    else:
        scope.extend(conditions)
    qualifier = "・".join(scope) if japanese else ", ".join(scope)
    lines = []
    for value, unit, source in values:
        if japanese:
            origin = f"{source}の" if source else ""
            lines.append(f"{qualifier}。{origin}{name} は {value}{unit or ''}。")
        else:
            origin = f" ({source})" if source else ""
            shown = f"{value} {unit}" if unit else value
            lines.append(f"{qualifier}. {name}{origin} is {shown}.")
    for source, quotes in priorities.items():
        if not any(origin == source for _, _, origin in values):
            raise ValueError("A priority must refer to a stated source")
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
        preferred_values = {comparison for (_, _, source), comparison in values.items() if source in priorities}
        if len(priorities) == len(preferred_values) == 1:
            return lines
    lines.append(f"{name} の値と適用条件は要確認です。" if japanese else
                 f"The values and applicability of {name} need review.")
    return lines


def candidate_from_structure(result, original):
    _check_object(result, OUTPUT_SCHEMA)
    content, items, notes = result["content"], result["settings"], result["notes"]
    if type(content) is not str or type(items) is not list or type(notes) is not list:
        raise ValueError("Invalid candidate content")
    if items and content.strip():
        raise ValueError("Setting candidates require cited notes")
    lines = [content.strip()] if content.strip() else []
    japanese = bool(_JAPANESE.search(original))
    for group in _read_settings(items, original):
        lines.extend(_render_group(group, japanese))
    lines.extend(_excerpt(note, original) for note in notes)
    if not lines:
        raise ValueError("Candidate content is empty")
    return {"content": "\n".join(lines), "kind": result["kind"], "source_kind": result["source_kind"]}

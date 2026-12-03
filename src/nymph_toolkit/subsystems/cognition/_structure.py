"""Recognize explicit roles and taught predicate properties in one short clause."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit._event_observation import EVENT_FIELDS
from ._model import atom

ROLES = {"が": "actor", "は": "actor", "を": "target"}


def predicate_index(entries):
    if type(entries) is not list or not 1 <= len(entries) <= 64:
        raise ValueError("japanese_predicates requires 1..64 entries")
    index = {}
    for entry in entries:
        if type(entry) is not dict or set(entry) != {"surface", "base_form", "tense", "negated"}:
            raise ValueError("Each predicate requires surface, base_form, tense and negated")
        key = atom(entry["surface"]), atom(entry["base_form"])
        tense, negated = entry["tense"], entry["negated"]
        if tense not in ("nonpast", "past") or type(negated) is not bool:
            raise ValueError("Invalid predicate tense or negated flag")
        if key in index:
            raise ValueError("Duplicate predicate surface/base form")
        index[key] = tense, negated
    return index


def _clause_roles(text, tokens, end):
    roles, start = {}, 0
    for token in tokens:
        role = ROLES.get(token["surface"])
        if role is None:
            continue
        stop = token["start"]
        if stop <= start or role in roles:
            return None
        roles[role] = {"text": text[start:stop], "start": start, "end": stop, "particle": token["surface"]}
        start = token["end"]
    return roles if len(roles) == 2 and start == end else None


def interpret(segmentation, predicates):
    text = segmentation["text"]
    if segmentation["ambiguous"]:
        return {"status": "ambiguous", "text": text}

    tokens = segmentation["candidates"][0]["tokens"]
    if any(token["base_form"] is None for token in tokens):
        return {"status": "insufficient_evidence", "text": text}

    action = tokens[-1]
    features = predicates.get((action["surface"], action["base_form"]))
    roles = _clause_roles(text, tokens[:-1], action["start"])
    embedded_predicate = any((token["surface"], token["base_form"]) in predicates for token in tokens[:-1])
    if features is None or roles is None or embedded_predicate:
        return {"status": "unsupported_structure", "text": text}

    tense, negated = features
    return {
        "status": "interpreted", "text": text, **roles,
        "action": action, "tense": tense, "negated": negated,
    }


def compare_observation(parsed, event):
    if parsed["status"] != "interpreted":
        return {"status": "insufficient_evidence", "interpretation": parsed}

    features = {
        "actor": parsed["actor"]["text"],
        "target": parsed["target"]["text"],
        "action": parsed["action"]["base_form"],
        "negated": parsed["negated"],
    }
    differences = [
        {"field": field, "text": features[field], "observation": event[field]}
        for field in EVENT_FIELDS if features[field] != event[field]
    ]
    return {
        "status": "differs" if differences else "matches",
        "interpretation": parsed,
        "differences": differences,
    }

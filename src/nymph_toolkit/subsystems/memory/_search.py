"""Match explicit groups of equivalent phrases without altering the stored record."""

# SPDX-License-Identifier: Apache-2.0
import unicodedata


def _normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def normalize_concepts(concepts):
    if type(concepts) not in (list, tuple) or not 1 <= len(concepts) <= 4:
        raise ValueError("search expects one to four concept groups")
    normalized = []
    for group in concepts:
        if type(group) not in (list, tuple) or not 1 <= len(group) <= 6:
            raise ValueError("each concept group requires one to six phrases")
        phrases = []
        for value in group:
            if type(value) is not str or "\x00" in value:
                raise ValueError("each search phrase must be text")
            phrase = _normalized(value)
            if not 1 <= len(phrase) <= 64:
                raise ValueError("each normalized search phrase requires one to 64 characters")
            phrases.append(phrase)
        if len(set(phrases)) != len(phrases):
            raise ValueError("each concept group must contain distinct normalized phrases")
        normalized.append(tuple(phrases))
    return tuple(normalized)


def match_record(record, concepts):
    text = _normalized(record["content"])
    terms = []
    primary = 0
    for group in concepts:
        term = next((phrase for phrase in group if phrase in text), None)
        if term is None:
            return None
        terms.append(term)
        primary += term == group[0]
    return {
        "record_id": record["record_id"],
        "sequence": record["sequence"],
        "source": record["source"],
        "source_kind": record["source_kind"],
        "matched_terms": terms,
        "primary_matches": primary,
    }

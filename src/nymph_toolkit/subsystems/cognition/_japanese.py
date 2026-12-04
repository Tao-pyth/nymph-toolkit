"""Bounded Japanese vocabulary, candidate ranking, and evidence queries."""

# SPDX-License-Identifier: Apache-2.0
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass

from nymph_toolkit.contracts.framing import result_frame_budget

from ._model import atom, query, validate_sample
from ._store import Store
from ._structure import compare_observation, interpret


def parse_annotation(annotation):
    if type(annotation) is not list or not 1 <= len(annotation) <= 32:
        raise ValueError("annotation requires 1..32 surface/base-form pairs")
    surfaces, base_forms = [], []
    for pair in annotation:
        if type(pair) is not list or len(pair) != 2:
            raise ValueError("Each annotation item requires a surface and a base form")
        surface, base_form = pair
        surfaces.append(atom(surface))
        base_forms.append(atom(base_form))
    return surfaces, base_forms


@dataclass(frozen=True)
class _Token:
    surface: str
    base_form: str | None
    start: int
    end: int
    support: int


@dataclass(frozen=True)
class _Reading:
    tokens: tuple = ()
    unknown_characters: int = 0
    support: int = 0

    def prepend(self, token):
        unknown = len(token.surface) if token.base_form is None else 0
        return _Reading((token, *self.tokens), self.unknown_characters + unknown,
                        self.support + token.support)

    def quality(self):
        return self.unknown_characters, len(self.tokens), -self.support

    def rank(self):
        order = tuple((token.end, token.surface, token.base_form or "") for token in self.tokens)
        return self.quality(), order


def _pairs(sample):
    return set(zip(sample["tokens"], sample["base_forms"], strict=True))


def _lexicon(samples, limit):
    counts = Counter()
    for _, sample in samples:
        counts.update(_pairs(sample))
    forms = defaultdict(list)
    for (surface, base_form), count in counts.items():
        forms[surface].append((base_form, count))
    by_initial = defaultdict(list)
    for surface, forms_and_counts in forms.items():
        ranked = sorted(forms_and_counts, key=lambda choice: (-choice[1], choice[0]))
        by_initial[surface[0]].append((surface, ranked[:limit]))
    return by_initial


def _top(readings, limit):
    return sorted(readings, key=_Reading.rank)[:limit]


def _ranked_readings(text, lexicon, limit):
    # An unknown token can be followed by a known token or the end of the text.
    known_first = [[] for _ in text] + [[_Reading()]]
    all_readings = [[] for _ in text] + [[_Reading()]]
    for start in range(len(text) - 1, -1, -1):
        known = []
        for surface, forms in lexicon.get(text[start], ()):
            if not text.startswith(surface, start):
                continue
            end = start + len(surface)
            for base_form, support in forms:
                token = _Token(surface, base_form, start, end, support)
                known.extend(tail.prepend(token) for tail in all_readings[end])
        known_first[start] = _top(known, limit)
        unknown = []
        for end in range(start + 1, len(text) + 1):
            if known_first[end]:
                token = _Token(text[start:end], None, start, end, 0)
                unknown.extend(tail.prepend(token) for tail in known_first[end])
        all_readings[start] = _top(known_first[start] + unknown, limit)
    return all_readings[0]


def segment(samples, text, limit, max_frame_bytes):
    retained = max(2, limit)
    readings = _ranked_readings(text, _lexicon(samples, retained), retained)
    result = {
        "text": text,
        "ambiguous": len(readings) > 1 and readings[0].quality() == readings[1].quality(),
        "candidates": [
            {"tokens": [asdict(token) for token in reading.tokens]} for reading in readings[:limit]
        ],
    }

    # Rank first so capacity cannot change the winner or conceal an ambiguity.
    # The 64-byte input and base-form limits guarantee one whole reading fits
    # the minimum 64 KiB frame, including escaped strings and token metadata.
    while len(result["candidates"]) > 1 and result_frame_budget(result) > max_frame_bytes:
        result["candidates"].pop()
        result["truncated"] = True
    return result


class JapaneseStore(Store):
    application_id = 0x4E544B4A

    def __init__(self, path, provider):
        super().__init__(path, provider, enable_revision=True)

    @staticmethod
    def _validate_sample(sample):
        if type(sample) is not dict or "base_forms" not in sample:
            raise ValueError("Missing Japanese annotation")
        base_forms = sample["base_forms"]
        legacy = {key: value for key, value in sample.items() if key != "base_forms"}
        validate_sample(legacy)
        if (legacy["concepts"] or type(base_forms) is not list
                or len(base_forms) != len(legacy["tokens"])):
            raise ValueError("Invalid Japanese annotation")
        for base_form in base_forms:
            atom(base_form)

    def _get_annotation(self, record_id):
        sample = self._get_revision(record_id)
        if isinstance(sample, dict):
            return {
                "record_id": sample["record_id"],
                "fingerprint": sample["fingerprint"],
                "source_kind": sample["source_kind"],
                "annotation": [list(pair) for pair in zip(sample["tokens"], sample["base_forms"], strict=True)],
                "revision": sample["revision"],
            }
        return sample

    def _segment(self, text, limit, max_frame_bytes):
        return segment(self._samples(), text, limit, max_frame_bytes)

    def _interpret(self, text, predicates, max_frame_bytes):
        return interpret(self._segment(text, 1, max_frame_bytes), predicates)

    def _compare_observation(self, text, predicates, event, max_frame_bytes):
        return compare_observation(self._interpret(text, predicates, max_frame_bytes), event)

    def _inspect_form(self, surface, base_form, after, limit):
        supports = [(sequence, sample) for sequence, sample in self._samples()
                    if (surface, base_form) in _pairs(sample)]
        available = [
            dict(sequence=sequence, record_id=sample["record_id"],
                 fingerprint=sample["fingerprint"], source_kind=sample["source_kind"])
            for sequence, sample in supports if sequence > after
        ]
        evidence = available[:limit]
        return {
            "surface": surface,
            "base_form": base_form,
            "support": len(supports),
            "evidence": evidence,
            "after": evidence[-1]["sequence"] if evidence else after,
            "has_more": len(available) > limit,
        }


def form_query(surface, base_form, after, limit):
    token, _, after, limit = query(surface, None, after, limit)
    return token, atom(base_form), after, limit

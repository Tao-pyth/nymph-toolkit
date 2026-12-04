"""Bounded Japanese dialogue state owned by the Cognition worker."""

# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from dataclasses import dataclass, field

from nymph_toolkit.contracts import OperationFailure

MAX_CONVERSATIONS = 64
_REFERENCES = {
    "何をした？": ("past", None),
    "その人は何をした？": ("past", "actor"),
    "誰がそれをした？": ("past", "target"),
    "何をする？": ("nonpast", None),
}


@dataclass(frozen=True)
class _Evidence:
    turn: int
    text: str
    actor: str
    target: str
    action: str
    negated: bool
    tense: str

    @property
    def meaning(self):
        return self.actor, self.target, self.action, self.negated, self.tense

    def details(self):
        return {name: getattr(self, name) for name in (
            "turn", "text", "actor", "target", "action", "negated", "tense",
        )}


@dataclass
class _Conversation:
    facts: dict = field(default_factory=dict)
    focus: _Evidence | None = None
    pending: tuple[_Evidence, ...] = ()
    last: tuple[int, str, dict] | None = None

    def _answer(self, entry):
        self.focus = entry
        self.pending = ()
        return {
            "status": "answered", "reply": f"発話では「{entry.text}」と述べています。",
            "evidence": entry.details(),
        }

    def _ask(self):
        choices = [{"number": number, **entry.details()}
                   for number, entry in enumerate(self.pending, 1)]
        return {"status": "clarify", "reply": "どの発話ですか？番号で指定してください。", "choices": choices}

    def _reference(self, tense, role):
        if role is not None and self.focus is None:
            return _insufficient("no_reference")
        candidates = [entry for entry in self.facts.values() if entry.tense == tense]
        if role is not None:
            referent = getattr(self.focus, role)
            candidates = [entry for entry in candidates if getattr(entry, role) == referent]
        if not candidates:
            return _insufficient("no_evidence")
        if len(candidates) == 1:
            return self._answer(candidates[0])
        self.pending = tuple(sorted(candidates, key=lambda entry: entry.turn))
        return self._ask()

    def respond(self, turn, text, interpret):
        if self.pending:
            for number, entry in enumerate(self.pending, 1):
                if text == f"{number}番":
                    return self._answer(entry)
            return self._ask()
        if text in _REFERENCES:
            return self._reference(*_REFERENCES[text])
        parsed = interpret(text)
        if isinstance(parsed, OperationFailure):
            return parsed
        if parsed["status"] != "interpreted":
            return _insufficient(parsed["status"])
        entry = _Evidence(
            turn, parsed["text"], parsed["actor"]["text"], parsed["target"]["text"],
            parsed["action"]["base_form"], parsed["negated"], parsed["tense"],
        )
        self.facts[entry.meaning] = self.focus = entry
        return {"status": "acknowledged", "reply": "この会話の発話として受け取りました。", "evidence": entry.details()}


def _insufficient(reason):
    return {"status": "insufficient_evidence", "reason": reason, "reply": "答えに使える発話を特定できません。"}


class Dialogue:
    """Keep bounded, independent conversations for one Cognition service lifetime."""

    def __init__(self):
        self.conversations = {}

    def discard_first(self, conversation_id):
        """Discard an unpublished first turn after Core denies its slot."""
        del self.conversations[conversation_id]

    def submit(self, conversation_id, turn, text, interpret):
        """Process a validated turn on the Cognition worker and return a detached receipt.

        Only the latest accepted turn can be queried again. A capacity, ordering
        or interpretation failure leaves the previous receipt available.
        """
        conversation = self.conversations.get(conversation_id)
        if conversation is None:
            if turn != 1:
                return OperationFailure("dialogue.turn_conflict", "An unused conversation must start at turn 1")
            if len(self.conversations) >= MAX_CONVERSATIONS:
                return OperationFailure("dialogue.capacity", "The runtime conversation capacity is full")
            conversation = _Conversation()
        else:
            last_turn, last_text, last_result = conversation.last
            if turn == last_turn and text == last_text:
                return deepcopy(last_result)
            if turn != last_turn + 1:
                return OperationFailure("dialogue.turn_conflict", "Expected the next turn or the exact last turn")
        response = conversation.respond(turn, text, interpret)
        if isinstance(response, OperationFailure):
            return response
        result = {"conversation_id": conversation_id, "turn": turn, **response}
        conversation.last = turn, text, result
        self.conversations[conversation_id] = conversation
        return deepcopy(result)

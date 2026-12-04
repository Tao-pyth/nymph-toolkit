"""Turn validation and caller lifetime shared by the dialogue adapter and Cognition."""

# SPDX-License-Identifier: Apache-2.0
import asyncio

MAX_TURNS = 24


async def wait_for_turn(task):
    """Wait for an owned turn without extending the caller's own deadline.

    The service keeps its busy flag and drains the task at stop. After a
    caller leaves, consume any late exception while preserving it on the task.
    """
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        task.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        raise


def validate_turn(conversation_id, turn, text):
    """Validate the shared UTF-8 bounds and turn number, raising ValueError on invalid input."""
    if (type(conversation_id) is not str or not conversation_id
            or conversation_id != conversation_id.strip() or "\x00" in conversation_id
            or len(conversation_id.encode("utf-8")) > 128):
        raise ValueError("conversation_id requires nonempty trimmed text without NUL, at most 128 UTF-8 bytes")
    if type(turn) is not int or not 1 <= turn <= MAX_TURNS:
        raise ValueError(f"turn must be an integer in 1..{MAX_TURNS}")
    if (type(text) is not str or not text or len(text.encode("utf-8")) > 64
            or "\x00" in text or any(character.isspace() for character in text)):
        raise ValueError("text requires nonempty text without whitespace or NUL, at most 64 UTF-8 bytes")

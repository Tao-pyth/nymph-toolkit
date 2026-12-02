"""Forward text turns to the explicitly selected Cognition provider."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit._dialogue_turn import validate_turn
from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, RuntimeService
from nymph_toolkit.contracts.text_dialogue import COGNITION_DIALOGUE_CONTRACT, TEXT_DIALOGUE_CONTRACT
from nymph_toolkit.adapter_support import InputAdapter, provider_id

__all__ = ["factory"]


class _TextDialogue(InputAdapter):
    def __init__(self, context, config):
        if type(config) is not dict or set(config) != {"cognition_module_id"}:
            raise ValueError("Text Dialogue requires cognition_module_id")
        provider = provider_id(config["cognition_module_id"])
        super().__init__(
            context, TEXT_DIALOGUE_CONTRACT, {"submit_turn": self.submit_turn},
            {COGNITION_DIALOGUE_CONTRACT.key: provider},
        )

    async def submit_turn(self, conversation_id, *, turn, text):
        try:
            validate_turn(conversation_id, turn, text)
        except ValueError as error:
            return OperationFailure("dialogue.invalid", str(error))
        return await self.submit(
            self.forward, COGNITION_DIALOGUE_CONTRACT, "submit_turn",
            [conversation_id], {"turn": turn, "text": text},
        )


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    return _TextDialogue(context, config)

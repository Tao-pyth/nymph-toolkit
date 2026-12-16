"""Forward text turns to the explicitly selected Cognition provider."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit._dialogue_turn import validate_turn, wait_for_turn
from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, RuntimeService
from nymph_toolkit.contracts.text_dialogue import COGNITION_DIALOGUE_CONTRACT, TEXT_DIALOGUE_CONTRACT
from nymph_toolkit.adapter_support import InputAdapter, provider_id

__all__ = ["factory"]


class _TextDialogue(InputAdapter):
    # A custom transport may finish waiting before Cognition knows whether
    # the turn was accepted. This adapter still owns the forward task. Stop
    # drains it before closing the link, and only the caller can resubmit.
    _wait_for_admitted = staticmethod(wait_for_turn)

    def __init__(self, context, config):
        if type(config) is not dict or set(config) != {"cognition_module_id"}:
            raise ValueError("Text Dialogue requires cognition_module_id")
        # Validate the selected module before advertising an operation. The first
        # use binds that exact Cognition provider through Core. Custom UIs can
        # choose IDs and collect text differently. They must forward the turn
        # unchanged: the selected provider owns its receipt and shares Runtime
        # capacity with the other providers, including those in child processes.
        provider = provider_id(config["cognition_module_id"])
        super().__init__(
            context, TEXT_DIALOGUE_CONTRACT, {"submit_turn": self.submit_turn},
            {COGNITION_DIALOGUE_CONTRACT.key: provider},
        )

    async def submit_turn(self, conversation_id, *, turn, text):
        """Forward one validated turn and return Cognition's receipt or failure.

        A repeated final turn can recover its receipt within the same Runtime.
        An unknown transport outcome propagates to the caller.
        """
        try:
            validate_turn(conversation_id, turn, text)
        except ValueError as error:
            return OperationFailure("dialogue.invalid", str(error))
        # Cognition owns the conversation. Forward once so only the caller can
        # decide to reconcile a lost reply with the same turn and text.
        return await self.submit(
            self.forward, COGNITION_DIALOGUE_CONTRACT, "submit_turn",
            [conversation_id], {"turn": turn, "text": text},
        )


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    """Register text dialogue on Core's context and return an unstarted service.

    Supply a dict with the configured cognition_module_id and at least 65536
    frame bytes. Invalid settings raise ValueError before registration. Start
    opens admission. Stop drains the accepted turn before releasing its link,
    including when the caller has already stopped waiting for the result.
    """
    return _TextDialogue(context, config)

"""Text dialogue input and optional Japanese Cognition capabilities."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

TEXT_DIALOGUE_KEY = ContractKey("ntk.text.dialogue", "1")
COGNITION_DIALOGUE_KEY = ContractKey("ntk.cognition.japanese.dialogue", "1")
_OPERATIONS = (OperationSpec("submit_turn", OperationMode.ASYNC),)
TEXT_DIALOGUE_CONTRACT = ContractSpec(TEXT_DIALOGUE_KEY, _OPERATIONS)
COGNITION_DIALOGUE_CONTRACT = ContractSpec(COGNITION_DIALOGUE_KEY, _OPERATIONS)

__all__ = [
    "TEXT_DIALOGUE_KEY", "TEXT_DIALOGUE_CONTRACT",
    "COGNITION_DIALOGUE_KEY", "COGNITION_DIALOGUE_CONTRACT",
]

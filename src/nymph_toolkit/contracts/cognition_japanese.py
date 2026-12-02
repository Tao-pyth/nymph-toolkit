"""Optional evidence-backed Japanese segmentation and teacher annotation."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

COGNITION_JAPANESE_KEY = ContractKey("ntk.cognition.japanese", "1")
COGNITION_JAPANESE_CONTRACT = ContractSpec(COGNITION_JAPANESE_KEY, tuple(
    OperationSpec(name, OperationMode.ASYNC)
    for name in ("teach", "correct", "get_annotation", "segment", "inspect_form")
))

__all__ = ["COGNITION_JAPANESE_KEY", "COGNITION_JAPANESE_CONTRACT"]

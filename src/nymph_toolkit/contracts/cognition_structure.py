"""Optional interpretation of short Japanese clauses with taught predicates."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

COGNITION_STRUCTURE_KEY = ContractKey("ntk.cognition.japanese.structure", "1")
COGNITION_STRUCTURE_CONTRACT = ContractSpec(
    COGNITION_STRUCTURE_KEY, (OperationSpec("interpret", OperationMode.ASYNC),),
)

__all__ = ["COGNITION_STRUCTURE_KEY", "COGNITION_STRUCTURE_CONTRACT"]

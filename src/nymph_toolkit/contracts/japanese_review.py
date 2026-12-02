"""Explicit teacher review of proposed Japanese learning annotations."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

COGNITION_REVIEW_KEY = ContractKey("ntk.cognition.japanese.review", "1")
TEACHER_REVIEW_KEY = ContractKey("ntk.teacher.japanese_review", "1")
_OPERATIONS = tuple(
    OperationSpec(name, OperationMode.ASYNC) for name in ("propose", "get_candidate", "decide")
)
COGNITION_REVIEW_CONTRACT = ContractSpec(COGNITION_REVIEW_KEY, _OPERATIONS)
TEACHER_REVIEW_CONTRACT = ContractSpec(TEACHER_REVIEW_KEY, _OPERATIONS)

__all__ = [
    "COGNITION_REVIEW_KEY", "COGNITION_REVIEW_CONTRACT", "TEACHER_REVIEW_KEY", "TEACHER_REVIEW_CONTRACT",
]

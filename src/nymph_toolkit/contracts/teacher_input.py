"""Explicit teacher input for Japanese annotations, corrections, and evidence."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

TEACHER_INPUT_KEY = ContractKey("ntk.teacher.input", "1")
TEACHER_INPUT_CONTRACT = ContractSpec(TEACHER_INPUT_KEY, tuple(
    OperationSpec(name, OperationMode.ASYNC)
    for name in ("teach", "correct", "get_annotation", "segment", "inspect_form")
))

__all__ = ["TEACHER_INPUT_KEY", "TEACHER_INPUT_CONTRACT"]

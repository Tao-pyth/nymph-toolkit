"""Candidate preparation through a Core-authorized connection (ADR 0033)."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

INPUT_CANDIDATE_KEY = ContractKey("ntk.input.prepare", "1")
INPUT_CANDIDATE_CONTRACT = ContractSpec(
    INPUT_CANDIDATE_KEY, (OperationSpec("prepare", OperationMode.ASYNC),)
)
INPUT_LEDGER_KEY = ContractKey("ntk.input.candidate_ledger", "1")
INPUT_LEDGER_CONTRACT = ContractSpec(INPUT_LEDGER_KEY, tuple(
    OperationSpec(name, OperationMode.ASYNC) for name in ("stage", "get_candidate", "adopt")
))

__all__ = [
    "INPUT_CANDIDATE_KEY", "INPUT_CANDIDATE_CONTRACT", "INPUT_LEDGER_KEY", "INPUT_LEDGER_CONTRACT",
]

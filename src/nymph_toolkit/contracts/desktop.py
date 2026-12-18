"""Read-only Desktop observations, ADR 0078."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

DESKTOP_KEY = ContractKey("ntk.desktop.observation", "1")
DESKTOP_CONTRACT = ContractSpec(DESKTOP_KEY, (
    OperationSpec("status", OperationMode.ASYNC),
    OperationSpec("snapshot", OperationMode.ASYNC),
    OperationSpec("read_events", OperationMode.ASYNC),
))

__all__ = ["DESKTOP_KEY", "DESKTOP_CONTRACT"]

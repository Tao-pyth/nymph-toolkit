"""Explicit local schedule registration and read-only time-window lookups."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

CALENDAR_READ_KEY = ContractKey("ntk.calendar.read", "1")
CALENDAR_READ_CONTRACT = ContractSpec(
    CALENDAR_READ_KEY, (OperationSpec("query", OperationMode.ASYNC),),
)
CALENDAR_WRITE_KEY = ContractKey("ntk.calendar.write", "1")
CALENDAR_WRITE_CONTRACT = ContractSpec(
    CALENDAR_WRITE_KEY, (OperationSpec("register", OperationMode.ASYNC),),
)

__all__ = [
    "CALENDAR_READ_KEY", "CALENDAR_READ_CONTRACT",
    "CALENDAR_WRITE_KEY", "CALENDAR_WRITE_CONTRACT",
]

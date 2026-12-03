"""Separate contracts for event observation, comparison and the teacher's selection."""

# SPDX-License-Identifier: Apache-2.0
from .connections import ContractKey, ContractSpec, OperationMode, OperationSpec

EVENT_OBSERVATION_KEY = ContractKey("ntk.event.observation", "1")
EVENT_OBSERVATION_CONTRACT = ContractSpec(EVENT_OBSERVATION_KEY, (
    OperationSpec("record", OperationMode.ASYNC),
    OperationSpec("get_observation", OperationMode.ASYNC),
))

COGNITION_OBSERVATION_ALIGNMENT_KEY = ContractKey("ntk.cognition.japanese.observation_alignment", "1")
COGNITION_OBSERVATION_ALIGNMENT_CONTRACT = ContractSpec(
    COGNITION_OBSERVATION_ALIGNMENT_KEY, (OperationSpec("compare", OperationMode.ASYNC),),
)

TEACHER_EVENT_ALIGNMENT_KEY = ContractKey("ntk.teacher.event_alignment", "1")
TEACHER_EVENT_ALIGNMENT_CONTRACT = ContractSpec(
    TEACHER_EVENT_ALIGNMENT_KEY, (OperationSpec("compare", OperationMode.ASYNC),),
)

__all__ = [
    "EVENT_OBSERVATION_KEY", "EVENT_OBSERVATION_CONTRACT",
    "COGNITION_OBSERVATION_ALIGNMENT_KEY", "COGNITION_OBSERVATION_ALIGNMENT_CONTRACT",
    "TEACHER_EVENT_ALIGNMENT_KEY", "TEACHER_EVENT_ALIGNMENT_CONTRACT",
]

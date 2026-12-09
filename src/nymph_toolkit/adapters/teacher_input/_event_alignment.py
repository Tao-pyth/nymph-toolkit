"""Resolve the original sentence and selected observation for Cognition's comparison."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit._event_observation import memory_evidence, record_identifier
from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, RuntimeService
from nymph_toolkit.contracts.event_observation import (
    COGNITION_OBSERVATION_ALIGNMENT_CONTRACT, EVENT_OBSERVATION_CONTRACT, TEACHER_EVENT_ALIGNMENT_CONTRACT,
)
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT
from nymph_toolkit.adapter_support import InputAdapter, provider_id


class _EventAlignment(InputAdapter):
    def __init__(self, context, config):
        if type(config) is not dict or set(config) != {"memory_module_id", "observation_module_id", "cognition_module_id"}:
            raise ValueError("Teacher event alignment requires Memory, Observation and Cognition module IDs")
        providers = {
            MEMORY_CONTRACT.key: provider_id(config["memory_module_id"]),
            EVENT_OBSERVATION_CONTRACT.key: provider_id(config["observation_module_id"]),
            COGNITION_OBSERVATION_ALIGNMENT_CONTRACT.key: provider_id(config["cognition_module_id"]),
        }
        super().__init__(context, TEACHER_EVENT_ALIGNMENT_CONTRACT, {"compare": self.compare}, providers)

    async def compare(self, record_id, observation_id):
        try:
            record_identifier(record_id)
            record_identifier(observation_id)
        except (ValueError, TypeError) as error:
            return OperationFailure("teacher.invalid", str(error))
        return await self.submit(self._compare, record_id, observation_id)

    async def _compare(self, record_id, observation_id):
        # Resolve the original first so its lookup failure is preserved. Only
        # Memory's explicit not-found result for the second ID means no observation.
        original = await self.forward(MEMORY_CONTRACT, "get", (record_id,), {})
        if not isinstance(original, dict):
            return original
        event = await self.forward(EVENT_OBSERVATION_CONTRACT, "get_observation", (observation_id,), {})
        if isinstance(event, OperationFailure) and event.code == "memory.not_found":
            return {
                "status": "missing_observation",
                "text_record": memory_evidence(original),
                "observation_id": observation_id,
            }
        if not isinstance(event, dict):
            return event
        compared = await self.forward(
            COGNITION_OBSERVATION_ALIGNMENT_CONTRACT, "compare",
            (original["content"],), {"event": event["event"]},
        )
        if not isinstance(compared, dict):
            return compared
        return dict(compared, text_record=memory_evidence(original), observation=event)


def alignment_factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    """Register the read-only compare operation and return an unstarted service.

    Supply Core's context and the memory_module_id, observation_module_id and
    cognition_module_id providers. Invalid configuration raises ValueError.
    The adapter obtains authorized links on demand and returns the comparison
    with both records' provenance. Lookup and transport failures propagate.
    Stop drains the admitted comparison before releasing its links.
    """
    return _EventAlignment(context, config)

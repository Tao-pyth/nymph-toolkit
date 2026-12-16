"""Store explicitly provided event observations through the selected public Memory contract."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit._event_observation import decode_observation, encode_event, record_identifier
from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, RuntimeService
from nymph_toolkit.contracts.event_observation import EVENT_OBSERVATION_CONTRACT
from nymph_toolkit.contracts.memory import MEMORY_CONTRACT
from nymph_toolkit.adapter_support import InputAdapter, provider_id

__all__ = ["factory"]


class _EventObservation(InputAdapter):
    def __init__(self, context, config):
        if type(config) is not dict or set(config) != {"memory_module_id"}:
            raise ValueError("Event Observation requires memory_module_id")
        memory = provider_id(config["memory_module_id"])
        handlers = {"record": self.record, "get_observation": self.get_observation}
        super().__init__(context, EVENT_OBSERVATION_CONTRACT, handlers, {MEMORY_CONTRACT.key: memory})

    async def record(self, record_id, *, event, source, occurred_at):
        try:
            record_identifier(record_id)
            content = encode_event(event)
            if type(source) is not str or type(occurred_at) is not str:
                raise ValueError("Event observation requires source and occurred_at strings")
        except (ValueError, TypeError) as error:
            return OperationFailure("event.invalid", str(error))
        # The caller supplies both provenance fields. Memory owns timestamp
        # normalization, ID conflicts and the commit whose reply can be lost.
        record = {
            "record_id": record_id, "kind": "experience", "source_kind": "observed",
            "content": content, "source": source, "occurred_at": occurred_at,
        }
        return await self.submit(self._read_result, "put", record)

    async def get_observation(self, record_id):
        try:
            record_identifier(record_id)
        except (ValueError, TypeError) as error:
            return OperationFailure("event.invalid", str(error))
        # A read can reconcile a previous uncertain write without submitting it again.
        return await self.submit(self._read_result, "get", record_id)

    async def _read_result(self, operation, value):
        result = await self.forward(MEMORY_CONTRACT, operation, (value,), {})
        if not isinstance(result, dict):
            return result
        try:
            return decode_observation(result)
        except (ValueError, KeyError, TypeError, RecursionError):
            return OperationFailure("event.not_observation", "Memory record does not have the expected observation format")


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    """Register record/get_observation and return an unstarted input service.

    Pass Core's initialization context and a dict containing only memory_module_id.
    Invalid settings raise ValueError before admission. On first use the
    service binds the selected Memory provider through Core. A storage or
    transport failure reaches the caller, who can read the same ID after an
    uncertain write. Stop waits for admitted work before releasing links.
    """
    return _EventObservation(context, config)

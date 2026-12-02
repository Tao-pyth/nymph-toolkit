"""Forward explicit teacher operations to a selected Japanese Cognition provider."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, RuntimeService
from nymph_toolkit.contracts.cognition_japanese import COGNITION_JAPANESE_CONTRACT
from nymph_toolkit.contracts.teacher_input import TEACHER_INPUT_CONTRACT
from nymph_toolkit.adapter_support import InputAdapter, provider_id, snapshot
from ._event_alignment import alignment_factory
from ._review import review_factory

__all__ = ["factory", "alignment_factory", "review_factory"]


class _TeacherInput(InputAdapter):
    def __init__(self, context, config):
        if type(config) is not dict or set(config) != {"cognition_module_id"}:
            raise ValueError("Teacher Input requires cognition_module_id")
        provider = provider_id(config["cognition_module_id"])
        # Register during Core initialization. Provider discovery needs a running
        # group, so InputAdapter checks the configured ID and contract on first use.
        handlers = {operation.name: getattr(self, operation.name)
                    for operation in TEACHER_INPUT_CONTRACT.operations}
        super().__init__(context, TEACHER_INPUT_CONTRACT, handlers,
                         {COGNITION_JAPANESE_CONTRACT.key: provider})

    async def _request(self, operation, *args, **kwargs):
        try:
            # A LOCAL caller can still mutate its annotation while a slot or link is
            # being acquired. Freeze the same JSON values a PROCESS peer would send.
            args, kwargs = snapshot([list(args), kwargs])
        except (TypeError, ValueError, RecursionError) as error:
            return OperationFailure("teacher.invalid", str(error))
        # submit owns admitted work through cancellation and drains it on stop
        # before closing links. Cognition owns the receipt for a write in doubt.
        return await self.submit(self.forward, COGNITION_JAPANESE_CONTRACT, operation, args, kwargs)

    async def teach(self, record_id, *, annotation):
        return await self._request("teach", record_id, annotation=annotation)

    async def correct(self, record_id, *, command_id, expected_revision, annotation):
        return await self._request(
            "correct", record_id, command_id=command_id,
            expected_revision=expected_revision, annotation=annotation,
        )

    async def get_annotation(self, record_id):
        return await self._request("get_annotation", record_id)

    async def segment(self, text, *, limit=3):
        return await self._request("segment", text, limit=limit)

    async def inspect_form(self, surface, base_form, *, after=0, limit=8):
        return await self._request("inspect_form", surface, base_form, after=after, limit=limit)


def factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    """Register the five teacher handlers and return their unstarted runtime service.

    Pass Core's initialization context and a dict containing cognition_module_id.
    The selected provider must advertise the Japanese Cognition contract. Invalid
    configuration or a frame limit below 65536 raises ValueError at construction.
    A missing or full provider yields TemporaryUnavailable on a request. Transport
    failures follow the Core link contract. After an uncertain write, get_annotation
    reads current state. Resubmitting a correction may apply it for the first time.
    """
    return _TeacherInput(context, config)

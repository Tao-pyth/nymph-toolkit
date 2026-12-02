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
        handlers = {operation.name: getattr(self, operation.name)
                    for operation in TEACHER_INPUT_CONTRACT.operations}
        super().__init__(context, TEACHER_INPUT_CONTRACT, handlers,
                         {COGNITION_JAPANESE_CONTRACT.key: provider})

    async def _request(self, operation, *args, **kwargs):
        try:
            args, kwargs = snapshot([list(args), kwargs])
        except (TypeError, ValueError, RecursionError) as error:
            return OperationFailure("teacher.invalid", str(error))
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
    return _TeacherInput(context, config)

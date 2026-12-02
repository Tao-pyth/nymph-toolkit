"""Expose author decisions on explicit, persisted Japanese candidates."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, RuntimeService
from nymph_toolkit.contracts.japanese_review import COGNITION_REVIEW_CONTRACT, TEACHER_REVIEW_CONTRACT
from nymph_toolkit.adapter_support import InputAdapter, provider_id, snapshot


class _TeacherReview(InputAdapter):
    def __init__(self, context, config):
        if type(config) is not dict or set(config) != {"cognition_module_id"}:
            raise ValueError("Japanese Review requires cognition_module_id")
        provider = provider_id(config["cognition_module_id"])
        handlers = {operation.name: getattr(self, operation.name) for operation in TEACHER_REVIEW_CONTRACT.operations}
        super().__init__(
            context, TEACHER_REVIEW_CONTRACT, handlers, {COGNITION_REVIEW_CONTRACT.key: provider},
        )

    async def _request(self, operation, *args, **kwargs):
        try:
            args, kwargs = snapshot([list(args), kwargs])
        except (TypeError, ValueError, RecursionError) as error:
            return OperationFailure("review.invalid", str(error))
        return await self.submit(self.forward, COGNITION_REVIEW_CONTRACT, operation, args, kwargs)

    async def propose(self, candidate_id, record_id, *, reason, annotation, expected_revision):
        return await self._request(
            "propose", candidate_id, record_id,
            reason=reason, annotation=annotation, expected_revision=expected_revision,
        )

    async def get_candidate(self, candidate_id):
        return await self._request("get_candidate", candidate_id)

    async def decide(self, candidate_id, *, decision):
        return await self._request("decide", candidate_id, decision=decision)


def review_factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    return _TeacherReview(context, config)

"""Expose author decisions on explicit, persisted Japanese candidates."""

# SPDX-License-Identifier: Apache-2.0
from nymph_toolkit.contracts import ModuleContextProtocol, OperationFailure, RuntimeService
from nymph_toolkit.contracts.japanese_review import COGNITION_REVIEW_CONTRACT, TEACHER_REVIEW_CONTRACT
from nymph_toolkit.adapter_support import InputAdapter, provider_id, snapshot


class _TeacherReview(InputAdapter):
    def __init__(self, context, config):
        if type(config) is not dict or set(config) != {"cognition_module_id"}:
            raise ValueError("Japanese Review requires cognition_module_id")
        # Register the advertised operations during initialization. On first
        # use InputAdapter binds this exact Cognition. A custom teacher UI can
        # change how it collects a vote while keeping the provider and IDs fixed.
        provider = provider_id(config["cognition_module_id"])
        handlers = {operation.name: getattr(self, operation.name) for operation in TEACHER_REVIEW_CONTRACT.operations}
        super().__init__(
            context, TEACHER_REVIEW_CONTRACT, handlers, {COGNITION_REVIEW_CONTRACT.key: provider},
        )

    async def _request(self, operation, *args, **kwargs):
        # Detach mutable annotations before waiting. The provider owns the
        # decision transaction. After a lost reply, query by ID rather than
        # submitting another decision. Stop drains the call before closing links.
        try:
            args, kwargs = snapshot([list(args), kwargs])
        except (TypeError, ValueError, RecursionError) as error:
            return OperationFailure("review.invalid", str(error))
        return await self.submit(self.forward, COGNITION_REVIEW_CONTRACT, operation, args, kwargs)

    async def propose(self, candidate_id, record_id, *, reason, annotation, expected_revision):
        """Submit a proposed annotation for an existing Memory record.

        Pass an explicit ID and reason, and None or the expected lesson revision.
        Return the stored candidate or the provider's validation/capacity failure.
        Proposing alone leaves the lesson unchanged.
        """
        return await self._request(
            "propose", candidate_id, record_id,
            reason=reason, annotation=annotation, expected_revision=expected_revision,
        )

    async def get_candidate(self, candidate_id):
        """Read the candidate, its provenance and any confirmed learning receipt.

        Use the original candidate ID after a lost reply. An unknown ID returns
        review.not_found; storage and transport failures remain observable.
        """
        return await self._request("get_candidate", candidate_id)

    async def decide(self, candidate_id, *, decision):
        """Approve or reject a stored candidate and return its recorded decision.

        Approving requires the expected revision and available capacity. A
        failed approval leaves the candidate pending. Query after an uncertain
        outcome to determine whether the provider committed.
        """
        return await self._request("decide", candidate_id, decision=decision)


def review_factory(context: ModuleContextProtocol, config: object) -> RuntimeService[object]:
    """Register the teacher-review contract and return an unstarted adapter.

    Supply Core's initialization context, at least 65536 frame bytes, and a
    dict with cognition_module_id. Invalid settings raise ValueError before
    registration. Start opens admission; stop drains accepted requests and
    closes the fixed provider link even after the original caller has left.
    """
    return _TeacherReview(context, config)

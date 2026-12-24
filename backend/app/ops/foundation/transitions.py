from dataclasses import replace
from datetime import UTC, datetime

from app.ops.foundation.models import (
    Deployment,
    Environment,
    QAGateAttestation,
    ReleaseState,
    _RELEASE_TRANSITION_SEAL,
)
from app.ops.foundation.ports import QAGateVerifier
from app.qa.foundation.models import Evidence


_LEGAL_TRANSITIONS: dict[ReleaseState, frozenset[ReleaseState]] = {
    ReleaseState.PENDING: frozenset(
        {ReleaseState.APPROVED, ReleaseState.FAILED}
    ),
    ReleaseState.APPROVED: frozenset(
        {ReleaseState.DEPLOYING, ReleaseState.FAILED}
    ),
    ReleaseState.DEPLOYING: frozenset(
        {ReleaseState.ACTIVE, ReleaseState.ROLLED_BACK, ReleaseState.FAILED}
    ),
    ReleaseState.ACTIVE: frozenset({ReleaseState.ROLLED_BACK}),
    ReleaseState.ROLLED_BACK: frozenset(),
    ReleaseState.FAILED: frozenset(),
}


class ReleaseTransitionError(ValueError):
    pass


def transition_release(
    deployment: Deployment,
    target: ReleaseState,
    *,
    evidence: tuple[Evidence, ...],
    approved_by: str | None = None,
    qa_gate_verifier: QAGateVerifier | None = None,
    transitioned_at: datetime | None = None,
) -> Deployment:
    if not isinstance(target, ReleaseState):
        raise ReleaseTransitionError("target must be a ReleaseState.")
    if target not in _LEGAL_TRANSITIONS[deployment.state]:
        raise ReleaseTransitionError(
            f"Illegal release transition: {deployment.state.value} -> {target.value}."
        )
    if not evidence:
        raise ReleaseTransitionError(
            "Release transitions require machine-produced Evidence."
        )
    if target == ReleaseState.APPROVED and not (
        approved_by and approved_by.strip()
    ):
        raise ReleaseTransitionError(
            "Approval transitions require an explicit approved_by identity."
        )

    effective_approver = approved_by or deployment.approved_by
    if (
        deployment.environment == Environment.PROD
        and not (effective_approver and effective_approver.strip())
    ):
        raise ReleaseTransitionError(
            "Production release transitions require an approved_by identity."
        )
    if (
        deployment.environment == Environment.PROD
        and target == ReleaseState.ROLLED_BACK
        and not (approved_by and approved_by.strip())
    ):
        raise ReleaseTransitionError(
            "Production rollback transitions require explicit human approval."
        )

    effective_qa_gate = deployment.qa_gate
    if (
        deployment.environment == Environment.PROD
        and target in {ReleaseState.DEPLOYING, ReleaseState.ACTIVE}
    ):
        if qa_gate_verifier is None:
            raise ReleaseTransitionError(
                "Production release is blocked: Phase 7 has no aggregate release "
                "gate yet. TODO: configure a deterministic QAGateVerifier."
            )
        qa_gate_result = qa_gate_verifier.verify_artifact(
            deployment.artifact_hash
        )
        if qa_gate_result.status != "passed":
            raise ReleaseTransitionError(
                "Production deployment requires passing Phase 7 QA evidence."
            )
        if (
            qa_gate_result.artifact_hash.casefold()
            != deployment.artifact_hash.casefold()
        ):
            raise ReleaseTransitionError(
                "Phase 7 QA evidence does not match the deployment artifact."
            )
        effective_qa_gate = QAGateAttestation._verified_from_result(qa_gate_result)
        if not effective_qa_gate.is_verified():
            raise ReleaseTransitionError(
                "Production deployment requires a verified Phase 7 QA receipt."
            )

    timestamp = transitioned_at or datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ReleaseTransitionError("Transition timestamps must be timezone-aware.")
    if timestamp < deployment.updated_at:
        raise ReleaseTransitionError(
            "Release transition time cannot precede the previous state update."
        )
    return replace(
        deployment,
        state=target,
        updated_at=timestamp,
        approved_by=effective_approver,
        qa_gate=effective_qa_gate,
        evidence=deployment.evidence + evidence,
        _transition_seal=_RELEASE_TRANSITION_SEAL,
    )

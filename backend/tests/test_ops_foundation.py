from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.ops.foundation import (
    Deployment,
    Environment,
    PipelineRun,
    ProviderOperation,
    QAGateAttestation,
    QAGateResult,
    ReleaseState,
    ReleaseTransitionError,
    transition_release,
)
from app.qa.foundation.models import Evidence

_ARTIFACT_HASH = "a" * 64


def _evidence(evidence_id: str = "pipeline-log") -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        kind="run-log",
        uri=f"file:///tmp/{evidence_id}.log",
        producer="ops-test",
    )


def _deployment(
    environment: Environment = Environment.DEV,
    *,
    state: ReleaseState = ReleaseState.PENDING,
    approved_by: str | None = None,
    evidence: tuple[Evidence, ...] = (),
) -> Deployment:
    now = datetime.now(UTC)
    return Deployment(
        deployment_id="deployment-1",
        project_id="project-1",
        artifact_hash=_ARTIFACT_HASH,
        environment=environment,
        state=state,
        created_at=now,
        updated_at=now,
        approved_by=approved_by,
        evidence=evidence,
    )


def _passing_qa_gate(
    artifact_hash: str = _ARTIFACT_HASH,
) -> QAGateResult:
    return QAGateResult(
        gate_run_id="qa-run-1",
        status="passed",
        artifact_hash=artifact_hash,
        evidence=(_evidence("qa-report"),),
    )


class _PassingQAGateVerifier:
    def __init__(self, result: QAGateResult) -> None:
        self.result = result
        self.verified_artifact_hash: str | None = None

    def verify_artifact(self, artifact_hash: str) -> QAGateResult:
        self.verified_artifact_hash = artifact_hash
        return self.result


def test_release_state_machine_rejects_illegal_transition() -> None:
    with pytest.raises(ReleaseTransitionError, match="Illegal release transition"):
        transition_release(
            _deployment(),
            ReleaseState.ACTIVE,
            evidence=(_evidence(),),
        )


def test_production_approval_requires_explicit_approver() -> None:
    with pytest.raises(ReleaseTransitionError, match="explicit approved_by"):
        transition_release(
            _deployment(Environment.PROD),
            ReleaseState.APPROVED,
            evidence=(_evidence(),),
        )


def test_production_deploy_requires_passing_qa_evidence_for_same_artifact() -> None:
    pending = _deployment(Environment.PROD)
    approved = transition_release(
        pending,
        ReleaseState.APPROVED,
        approved_by="release-manager",
        evidence=(_evidence("approval-audit"),),
    )

    with pytest.raises(ReleaseTransitionError, match="TODO: configure"):
        transition_release(
            approved,
            ReleaseState.DEPLOYING,
            evidence=(_evidence("deploy-log"),),
        )

    with pytest.raises(ReleaseTransitionError, match="does not match"):
        transition_release(
            approved,
            ReleaseState.DEPLOYING,
            qa_gate_verifier=_PassingQAGateVerifier(_passing_qa_gate("b" * 64)),
            evidence=(_evidence("deploy-log"),),
        )


def test_production_release_requires_approval_qa_and_machine_evidence() -> None:
    approved = transition_release(
        _deployment(Environment.PROD),
        ReleaseState.APPROVED,
        approved_by="release-manager",
        evidence=(_evidence("approval-audit"),),
    )
    deploying = transition_release(
        approved,
        ReleaseState.DEPLOYING,
        qa_gate_verifier=_PassingQAGateVerifier(_passing_qa_gate()),
        evidence=(_evidence("deployment-log"),),
    )
    active_verifier = _PassingQAGateVerifier(_passing_qa_gate())
    active = transition_release(
        deploying,
        ReleaseState.ACTIVE,
        qa_gate_verifier=active_verifier,
        evidence=(_evidence("health-check"),),
    )

    assert active.state == ReleaseState.ACTIVE
    assert active_verifier.verified_artifact_hash == _ARTIFACT_HASH
    assert active.approved_by == "release-manager"
    assert active.qa_gate is not None
    assert active.qa_gate.status == "passed"
    assert {item.evidence_id for item in active.evidence} == {
        "approval-audit",
        "deployment-log",
        "health-check",
    }


def test_unverified_qa_pass_claim_cannot_authorize_production() -> None:
    approved = transition_release(
        _deployment(Environment.PROD),
        ReleaseState.APPROVED,
        approved_by="release-manager",
        evidence=(_evidence("approval-audit"),),
    )
    deploying = transition_release(
        approved,
        ReleaseState.DEPLOYING,
        qa_gate_verifier=_PassingQAGateVerifier(_passing_qa_gate()),
        evidence=(_evidence("deployment-log"),),
    )
    unverified = QAGateAttestation(
        gate_run_id="forged-qa-run",
        status="passed",
        artifact_hash=_ARTIFACT_HASH,
        evidence=(_evidence("unverified-report"),),
    )

    with pytest.raises(ValueError, match="verified Phase 7 QA receipt"):
        replace(deploying, qa_gate=unverified)


def test_deployment_and_pipeline_claims_require_evidence() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValueError, match="created by transition_release"):
        _deployment(state=ReleaseState.ACTIVE)

    pending = transition_release(
        _deployment(),
        ReleaseState.APPROVED,
        approved_by="release-manager",
        evidence=(_evidence("approval"),),
    )
    deploying = transition_release(
        pending,
        ReleaseState.DEPLOYING,
        evidence=(_evidence("deploying"),),
    )
    with pytest.raises(ReleaseTransitionError, match="require machine-produced"):
        transition_release(deploying, ReleaseState.ACTIVE, evidence=())

    with pytest.raises(ValueError, match="require machine-produced Evidence"):
        PipelineRun(
            run_id="pipeline-1",
            deployment_id="deployment-1",
            status="succeeded",
            started_at=now,
            completed_at=now + timedelta(seconds=1),
        )

    run = PipelineRun(
        run_id="pipeline-1",
        deployment_id="deployment-1",
        status="succeeded",
        started_at=now,
        completed_at=now + timedelta(seconds=1),
        evidence=(_evidence(),),
    )
    operation = ProviderOperation(
        operation_id="cloud-op-1",
        provider="test-provider",
        status="succeeded",
        evidence=(_evidence("provider-log"),),
    )
    assert run.evidence
    assert operation.evidence

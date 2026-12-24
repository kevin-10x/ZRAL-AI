from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Literal

from app.qa.foundation.models import Evidence


class Environment(StrEnum):
    DEV = "dev"
    STAGING = "staging"
    PROD = "prod"


class ReleaseState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    DEPLOYING = "deploying"
    ACTIVE = "active"
    ROLLED_BACK = "rolled_back"
    FAILED = "failed"


PipelineRunStatus = Literal["pending", "running", "succeeded", "failed", "cancelled"]
ProviderOperationStatus = Literal[
    "accepted",
    "in_progress",
    "succeeded",
    "failed",
    "rolled_back",
]
QAGateStatus = Literal["passed", "failed"]

_TERMINAL_PIPELINE_STATUSES = {"succeeded", "failed", "cancelled"}
_PIPELINE_STATUSES = _TERMINAL_PIPELINE_STATUSES | {"pending", "running"}
_SHA256_PATTERN = re.compile(r"^[a-fA-F0-9]{64}$")
_PROVIDER_OPERATION_STATUSES = {
    "accepted",
    "in_progress",
    "succeeded",
    "failed",
    "rolled_back",
}
_QA_GATE_VERIFICATION_SEAL = object()
_RELEASE_TRANSITION_SEAL = object()


def _validate_timestamp(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware.")


def _validate_artifact_hash(value: str, field_name: str) -> None:
    if not _SHA256_PATTERN.fullmatch(value):
        raise ValueError(f"{field_name} must be a SHA-256 hex digest.")


@dataclass(frozen=True)
class QAGateAttestation:
    """Evidence-backed Phase 7 result for the exact artifact being released.

    Phase 7 does not yet expose an aggregate release gate. Until it does,
    callers must not synthesize this value from partial test-run results.
    """

    gate_run_id: str
    status: QAGateStatus
    artifact_hash: str
    evidence: tuple[Evidence, ...]
    _verification_seal: object | None = field(
        default=None,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        if not self.gate_run_id.strip():
            raise ValueError("QA gate attestations require a run id.")
        if self.status not in {"passed", "failed"}:
            raise ValueError("QA gate status must be passed or failed.")
        _validate_artifact_hash(self.artifact_hash, "QA gate artifact_hash")
        if not self.evidence:
            raise ValueError("QA gate attestations require attached Evidence.")

    def is_verified(self) -> bool:
        return self._verification_seal is _QA_GATE_VERIFICATION_SEAL

    @classmethod
    def _verified_from_result(cls, result: QAGateResult) -> QAGateAttestation:
        return cls(
            gate_run_id=result.gate_run_id,
            status=result.status,
            artifact_hash=result.artifact_hash,
            evidence=result.evidence,
            _verification_seal=_QA_GATE_VERIFICATION_SEAL,
        )


@dataclass(frozen=True)
class QAGateResult:
    """Untrusted result returned by the configured Phase 7 verifier port."""

    gate_run_id: str
    status: QAGateStatus
    artifact_hash: str
    evidence: tuple[Evidence, ...]

    def __post_init__(self) -> None:
        if not self.gate_run_id.strip():
            raise ValueError("QA gate results require a run id.")
        if self.status not in {"passed", "failed"}:
            raise ValueError("QA gate status must be passed or failed.")
        _validate_artifact_hash(self.artifact_hash, "QA gate artifact_hash")
        if not self.evidence:
            raise ValueError("QA gate results require attached Evidence.")


@dataclass(frozen=True)
class Deployment:
    deployment_id: str
    project_id: str
    artifact_hash: str
    environment: Environment
    state: ReleaseState
    created_at: datetime
    updated_at: datetime
    approved_by: str | None = None
    qa_gate: QAGateAttestation | None = None
    evidence: tuple[Evidence, ...] = ()
    _transition_seal: object | None = field(
        default=None,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        if not self.deployment_id.strip():
            raise ValueError("Deployments require an id.")
        if not self.project_id.strip():
            raise ValueError("Deployments require a project id.")
        _validate_artifact_hash(self.artifact_hash, "Deployment artifact_hash")
        if not isinstance(self.environment, Environment):
            raise ValueError("Deployment environment must be an Environment.")
        if not isinstance(self.state, ReleaseState):
            raise ValueError("Deployment state must be a ReleaseState.")
        if self.state == ReleaseState.PENDING:
            if self._transition_seal is not None:
                raise ValueError("Pending deployments cannot carry a transition seal.")
        elif self._transition_seal is not _RELEASE_TRANSITION_SEAL:
            raise ValueError(
                "Non-pending deployments must be created by transition_release."
            )
        _validate_timestamp(self.created_at, "Deployment created_at")
        _validate_timestamp(self.updated_at, "Deployment updated_at")
        if self.created_at > self.updated_at:
            raise ValueError("Deployment updated_at cannot precede created_at.")
        if self.state != ReleaseState.PENDING and not self.evidence:
            raise ValueError(
                f"Deployment state '{self.state.value}' requires machine Evidence."
            )
        if self.state == ReleaseState.APPROVED and not (
            self.approved_by and self.approved_by.strip()
        ):
            raise ValueError("Approved deployments require approved_by.")
        if self.environment == Environment.PROD:
            if self.state != ReleaseState.PENDING and not (
                self.approved_by and self.approved_by.strip()
            ):
                raise ValueError(
                    "Production release transitions require an approved_by field."
                )
            if self.state in {
                ReleaseState.DEPLOYING,
                ReleaseState.ACTIVE,
                ReleaseState.ROLLED_BACK,
            }:
                if self.qa_gate is None or self.qa_gate.status != "passed":
                    raise ValueError(
                        "Production deployments require passing Phase 7 QA evidence."
                    )
                if not self.qa_gate.is_verified():
                    raise ValueError(
                        "Production deployments require a verified Phase 7 QA receipt."
                    )
                if self.qa_gate.artifact_hash.casefold() != self.artifact_hash.casefold():
                    raise ValueError(
                        "Production QA evidence must match the deployment artifact."
                    )

@dataclass(frozen=True)
class PipelineRun:
    run_id: str
    deployment_id: str
    status: PipelineRunStatus
    started_at: datetime
    completed_at: datetime | None = None
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        if not self.run_id.strip():
            raise ValueError("Pipeline runs require an id.")
        if not self.deployment_id.strip():
            raise ValueError("Pipeline runs require a deployment id.")
        if self.status not in _PIPELINE_STATUSES:
            raise ValueError("Pipeline status is invalid.")
        _validate_timestamp(self.started_at, "Pipeline started_at")
        if self.completed_at is not None and self.completed_at < self.started_at:
            raise ValueError("Pipeline completion cannot precede its start.")
        if self.completed_at is not None:
            _validate_timestamp(self.completed_at, "Pipeline completed_at")
        if self.status in _TERMINAL_PIPELINE_STATUSES:
            if self.completed_at is None:
                raise ValueError("Completed pipeline runs require completed_at.")
            if not self.evidence:
                raise ValueError(
                    "Completed pipeline runs require machine-produced Evidence."
                )
        elif self.completed_at is not None:
            raise ValueError("Incomplete pipeline runs cannot have completed_at.")


@dataclass(frozen=True)
class ProviderOperation:
    operation_id: str
    provider: str
    status: ProviderOperationStatus
    evidence: tuple[Evidence, ...]

    def __post_init__(self) -> None:
        if not self.operation_id.strip():
            raise ValueError("Provider operations require an id.")
        if not self.provider.strip():
            raise ValueError("Provider operations require a provider name.")
        if self.status not in _PROVIDER_OPERATION_STATUSES:
            raise ValueError("Provider operation status is invalid.")
        if not self.evidence:
            raise ValueError(
                "Provider operations require machine-produced Evidence."
            )

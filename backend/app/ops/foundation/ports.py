from typing import Protocol

from app.ops.foundation.models import (
    Deployment,
    ProviderOperation,
    QAGateResult,
)


class QAGateVerifier(Protocol):
    """Port to a deterministic Phase 7 release-gate aggregator.

    Phase 7 currently has no aggregate release gate, so production transitions
    remain blocked until an implementation can attest the exact artifact.
    """

    def verify_artifact(self, artifact_hash: str) -> QAGateResult:
        """Return the machine-produced QA decision and its Evidence."""


class CloudProvider(Protocol):
    """Provider-neutral contract; concrete cloud integrations are added in 8.4."""

    def deploy(self, deployment: Deployment) -> ProviderOperation:
        """Start the deployment represented by a guarded DEPLOYING release."""

    def get_operation(self, operation_id: str) -> ProviderOperation:
        """Return provider status together with machine-produced Evidence."""

    def rollback(
        self,
        deployment: Deployment,
        *,
        approved_by: str,
    ) -> ProviderOperation:
        """Start a human-approved rollback and return operation Evidence."""

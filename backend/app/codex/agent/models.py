from dataclasses import dataclass
from enum import StrEnum
from typing import Literal


class ProposalStatus(StrEnum):
    REJECTED = "rejected"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED_BY_REVIEWER = "rejected_by_reviewer"


CheckStatus = Literal["passed", "failed", "unavailable"]
FastCheckName = Literal["type_check", "lint"]


@dataclass(frozen=True)
class AgentTask:
    id: str
    title: str
    description: str
    target_files: tuple[str, ...]


@dataclass(frozen=True)
class FastCheckResult:
    check_name: FastCheckName
    status: CheckStatus
    summary: str
    details: tuple[str, ...] = ()


@dataclass(frozen=True)
class AgentProposal:
    id: str
    task_id: str
    status: ProposalStatus
    unified_diff: str
    changed_files: tuple[str, ...]
    base_hashes: tuple[tuple[str, str | None], ...]
    check_results: tuple[FastCheckResult, ...]
    rejection_reasons: tuple[str, ...]
    input_warnings: tuple[str, ...]
    reviewer_id: str | None = None
    review_reason: str | None = None

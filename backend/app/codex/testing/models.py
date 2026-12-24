from dataclasses import dataclass
from typing import Any

from app.codex.foundation import ArtefactIssue


@dataclass(frozen=True)
class ApiTestBinding:
    requirement_code: str
    method: str
    path: str
    expected_statuses: tuple[int, ...]
    request_json: Any = None
    query_params: dict[str, Any] | None = None
    expected_json: dict[str, Any] | None = None
    case_name: str | None = None


@dataclass(frozen=True)
class GeneratedTestFile:
    path: str
    content: str
    source_artefacts: tuple[str, ...]


@dataclass(frozen=True)
class TestGenerationWarning:
    code: str
    message: str
    artefact_id: str | None = None


@dataclass(frozen=True)
class TestGenerationReport:
    files: tuple[GeneratedTestFile, ...]
    missing_inputs: tuple[ArtefactIssue, ...]
    invalid_inputs: tuple[ArtefactIssue, ...]
    warnings: tuple[TestGenerationWarning, ...]
    generation_status: str = "generated_unverified"
    verification_status: str = "not_run"
    human_approval_required: bool = True

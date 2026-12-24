from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class ArtefactKind(StrEnum):
    REQUIREMENT = "requirement"
    SPEC = "spec"
    UUX = "uux"
    FORMAL = "formal"
    VERIFICATION = "verification"


class ArtefactStatus(StrEnum):
    DRAFT = "draft"
    VERIFIED = "verified"
    APPROVED = "approved"
    MISSING = "missing"


@dataclass(frozen=True)
class Artefact:
    id: str
    kind: ArtefactKind
    status: ArtefactStatus
    uri: str
    contentHash: str
    version: str | None = None


@dataclass(frozen=True)
class InspectedArtefact:
    artefact: Artefact
    content: Any = field(repr=False, compare=False)
    raw_content: bytes = field(repr=False, compare=False)
    source_artefact_id: str | None = None
    source_content_hash: str | None = None


@dataclass(frozen=True)
class ArtefactIssue:
    id: str | None
    kind: ArtefactKind | None
    uri: str | None
    message: str


@dataclass(frozen=True)
class ArtefactReport:
    workspace_uri: str
    present: tuple[InspectedArtefact, ...]
    missing: tuple[ArtefactIssue, ...]
    invalid: tuple[ArtefactIssue, ...]
    inspection_errors: tuple[str, ...] = ()
    _inspection_seal: object | None = field(
        default=None,
        repr=False,
        compare=False,
    )

    @property
    def workspace_path(self) -> Path:
        return Path(self.workspace_uri)

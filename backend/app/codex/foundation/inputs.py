from dataclasses import dataclass, field

from app.codex.foundation.models import (
    ArtefactIssue,
    ArtefactReport,
    InspectedArtefact,
)


_INSPECTION_SEAL = object()


@dataclass(frozen=True, init=False)
class CodegenInput:
    """Validated artefacts copied exclusively from an inspector report."""

    workspace_uri: str
    artefacts: tuple[InspectedArtefact, ...]
    missing: tuple[ArtefactIssue, ...]
    invalid: tuple[ArtefactIssue, ...]
    _input_seal: object = field(repr=False, compare=False)

    def __init__(self, report: ArtefactReport) -> None:
        if report._inspection_seal is not _INSPECTION_SEAL:
            raise ValueError("CodegenInput can only be created from an ArtefactInspector report")
        object.__setattr__(self, "workspace_uri", report.workspace_uri)
        object.__setattr__(self, "artefacts", report.present)
        object.__setattr__(self, "missing", report.missing)
        object.__setattr__(self, "invalid", report.invalid)
        object.__setattr__(self, "_input_seal", _INSPECTION_SEAL)

    @classmethod
    def from_report(cls, report: ArtefactReport) -> "CodegenInput":
        return cls(report)

    def is_inspected_input(self) -> bool:
        return self._input_seal is _INSPECTION_SEAL

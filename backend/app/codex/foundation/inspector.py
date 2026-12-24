from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.codex.foundation.inputs import _INSPECTION_SEAL
from app.codex.foundation.models import (
    Artefact,
    ArtefactIssue,
    ArtefactKind,
    ArtefactReport,
    ArtefactStatus,
    InspectedArtefact,
)
from app.phase5.state_machines import State, StateMachine, Transition
from app.schemas.architectures import ArchitectureOutput
from app.schemas.requirements import GeneratedRequirements, RequirementCandidate
from app.schemas.uiux import ScreenDesignResponse, ScreenDesignSpecification
from app.schemas.verification import FormalVerificationResponse, FormalVerificationSpec


MANIFEST_NAME = "codex-artefacts.json"
MAX_ARTEFACT_BYTES = 5 * 1024 * 1024


class _ManifestEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=120)
    kind: ArtefactKind
    uri: str = Field(min_length=1, max_length=500)
    version: str | None = Field(default=None, max_length=100)
    source_artefact_id: str | None = Field(default=None, min_length=1, max_length=120)
    source_content_hash: str | None = Field(
        default=None,
        pattern=r"^[a-fA-F0-9]{64}$",
    )

    @model_validator(mode="after")
    def validate_source_reference(self) -> "_ManifestEntry":
        if (self.source_artefact_id is None) != (self.source_content_hash is None):
            raise ValueError(
                "source_artefact_id and source_content_hash must be provided together"
            )
        if self.kind is not ArtefactKind.VERIFICATION and self.source_artefact_id is not None:
            raise ValueError("Only verification artefacts may declare a formal source")
        return self


class _Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artefacts: list[_ManifestEntry] = Field(min_length=1, max_length=200)


class ArtefactInspector:
    """Inspects files declared by a workspace-local artefact manifest."""

    def inspect(self, workspace: str | Path) -> ArtefactReport:
        workspace_path = Path(workspace).resolve()
        errors: list[str] = []
        present: list[InspectedArtefact] = []
        missing: list[ArtefactIssue] = []
        invalid: list[ArtefactIssue] = []
        seen_ids: set[str] = set()
        found_kinds: set[ArtefactKind] = set()

        if not workspace_path.exists() or not workspace_path.is_dir():
            return self._report(
                workspace_path,
                present,
                [
                    ArtefactIssue(
                        id=None,
                        kind=kind,
                        uri=None,
                        message="Workspace directory does not exist or is not a directory.",
                    )
                    for kind in ArtefactKind
                ],
                invalid,
                ("Workspace could not be inspected.",),
            )

        manifest_path = workspace_path / MANIFEST_NAME
        if not manifest_path.is_file():
            return self._report(
                workspace_path,
                present,
                [
                    ArtefactIssue(
                        id=None,
                        kind=kind,
                        uri=None,
                        message=f"{MANIFEST_NAME} is missing; no artefacts were assumed.",
                    )
                    for kind in ArtefactKind
                ],
                invalid,
                (f"Artefact manifest '{MANIFEST_NAME}' is missing.",),
            )

        try:
            manifest_bytes = manifest_path.read_bytes()
            manifest_data = json.loads(manifest_bytes)
            manifest = _Manifest.model_validate(manifest_data)
        except (OSError, json.JSONDecodeError, ValidationError) as error:
            message = self._safe_error(error)
            return self._report(
                workspace_path,
                present,
                [
                    ArtefactIssue(
                        id=None,
                        kind=kind,
                        uri=None,
                        message="No valid artefact declaration was available.",
                    )
                    for kind in ArtefactKind
                ],
                [
                    ArtefactIssue(
                        id=None,
                        kind=None,
                        uri=MANIFEST_NAME,
                        message=f"Manifest is invalid: {message}",
                    )
                ],
                (f"Artefact manifest could not be validated: {message}",),
            )

        for entry in manifest.artefacts:
            if entry.id in seen_ids:
                invalid.append(
                    ArtefactIssue(
                        id=entry.id,
                        kind=entry.kind,
                        uri=entry.uri,
                        message="Artefact identifiers must be unique in the manifest.",
                    )
                )
                continue
            seen_ids.add(entry.id)
            found_kinds.add(entry.kind)
            resolved_path = self._resolve_uri(workspace_path, entry.uri)
            if resolved_path is None:
                invalid.append(
                    ArtefactIssue(
                        id=entry.id,
                        kind=entry.kind,
                        uri=entry.uri,
                        message="Artefact URI must be a relative file path within the workspace.",
                    )
                )
                continue
            if not resolved_path.is_file():
                missing.append(
                    ArtefactIssue(
                        id=entry.id,
                        kind=entry.kind,
                        uri=entry.uri,
                        message="Declared artefact file does not exist.",
                    )
                )
                continue
            try:
                raw_content = resolved_path.read_bytes()
                if len(raw_content) > MAX_ARTEFACT_BYTES:
                    raise ValueError(
                        f"Artefact exceeds the {MAX_ARTEFACT_BYTES}-byte inspection limit."
                    )
                raw_data = json.loads(raw_content)
                content, declared_status = self._unwrap_envelope(raw_data)
                validated_content = self._validate_content(entry.kind, content)
            except (OSError, json.JSONDecodeError, ValidationError, ValueError) as error:
                invalid.append(
                    ArtefactIssue(
                        id=entry.id,
                        kind=entry.kind,
                        uri=entry.uri,
                        message=f"Artefact is invalid: {self._safe_error(error)}",
                    )
                )
                continue

            status_value = self._derive_status(
                entry.kind,
                declared_status,
                content,
            )
            artefact = Artefact(
                id=entry.id,
                kind=entry.kind,
                status=status_value,
                uri=entry.uri,
                contentHash=hashlib.sha256(raw_content).hexdigest(),
                version=entry.version,
            )
            present.append(
                InspectedArtefact(
                    artefact=artefact,
                    content=validated_content,
                    raw_content=raw_content,
                    source_artefact_id=entry.source_artefact_id,
                    source_content_hash=entry.source_content_hash.lower()
                    if entry.source_content_hash
                    else None,
                )
            )

        for kind in ArtefactKind:
            if kind not in found_kinds:
                missing.append(
                    ArtefactIssue(
                        id=None,
                        kind=kind,
                        uri=None,
                        message=f"No {kind.value} artefact was declared in the manifest.",
                    )
                )
        return self._report(workspace_path, present, missing, invalid, errors)

    @staticmethod
    def _resolve_uri(workspace: Path, uri: str) -> Path | None:
        relative = Path(uri)
        if relative.is_absolute() or ".." in relative.parts:
            return None
        try:
            resolved = (workspace / relative).resolve(strict=False)
            resolved.relative_to(workspace)
        except (OSError, ValueError):
            return None
        return resolved

    @staticmethod
    def _unwrap_envelope(data: Any) -> tuple[Any, str | None]:
        if isinstance(data, dict) and "content" in data:
            declared_status = data.get("artefact_status", data.get("status"))
            return data["content"], declared_status if isinstance(declared_status, str) else None
        declared_status = data.get("status") if isinstance(data, dict) else None
        return data, declared_status if isinstance(declared_status, str) else None

    @classmethod
    def _validate_content(cls, kind: ArtefactKind, content: Any) -> Any:
        if kind is ArtefactKind.FORMAL:
            formal_spec = FormalVerificationSpec.model_validate(content)
            StateMachine(
                states=tuple(
                    State(item.id, parent_id=item.parent_id, initial=item.initial)
                    for item in formal_spec.states
                ),
                transitions=tuple(
                    Transition(item.id, item.source, item.target)
                    for item in formal_spec.transitions
                ),
                initial=formal_spec.initial,
            )
            return formal_spec
        if kind is ArtefactKind.VERIFICATION:
            return FormalVerificationResponse.model_validate(content)
        if kind is ArtefactKind.SPEC:
            if isinstance(content, dict) and "specification" in content:
                content = content["specification"]
            return ArchitectureOutput.model_validate(content)
        if kind is ArtefactKind.REQUIREMENT:
            if isinstance(content, list):
                return [RequirementCandidate.model_validate(item) for item in content]
            return GeneratedRequirements.model_validate(content)
        if kind is ArtefactKind.UUX:
            records = content if isinstance(content, list) else [content]
            validated: list[dict[str, Any]] = []
            for record in records:
                if isinstance(record, dict) and "specification" in record:
                    parsed = ScreenDesignResponse.model_validate(record)
                    validated.append(
                        {
                            "name": parsed.name,
                            "status": parsed.status.value,
                            "version": parsed.version,
                            "specification": parsed.specification,
                        }
                    )
                else:
                    specification = ScreenDesignSpecification.model_validate(record)
                    validated.append(
                        {
                            "name": specification.screen_key or "Screen",
                            "status": "draft",
                            "version": None,
                            "specification": specification,
                        }
                    )
            if not validated:
                raise ValueError("At least one screen specification is required.")
            return validated
        raise ValueError(f"Unsupported artefact kind '{kind.value}'.")

    @staticmethod
    def _derive_status(
        kind: ArtefactKind,
        declared_status: str | None,
        content: Any,
    ) -> ArtefactStatus:
        if declared_status in {item.value for item in ArtefactStatus}:
            return ArtefactStatus(declared_status)
        if declared_status is not None:
            if kind is ArtefactKind.VERIFICATION and declared_status == "passed":
                return ArtefactStatus.VERIFIED
            return ArtefactStatus.DRAFT
        if kind is ArtefactKind.VERIFICATION and getattr(content, "status", None) == "passed":
            return ArtefactStatus.VERIFIED
        return ArtefactStatus.VERIFIED

    @staticmethod
    def _safe_error(error: Exception) -> str:
        message = str(error).strip()
        return message[:1000] if message else error.__class__.__name__

    @staticmethod
    def _report(
        workspace: Path,
        present: list[InspectedArtefact],
        missing: list[ArtefactIssue],
        invalid: list[ArtefactIssue],
        inspection_errors: tuple[str, ...],
    ) -> ArtefactReport:
        return ArtefactReport(
            workspace_uri=str(workspace),
            present=tuple(present),
            missing=tuple(missing),
            invalid=tuple(invalid),
            inspection_errors=inspection_errors,
            _inspection_seal=_INSPECTION_SEAL,
        )

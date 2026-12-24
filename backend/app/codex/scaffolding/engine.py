from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from app.codex.foundation import ArtefactIssue, ArtefactReport, CodegenInput
from app.codex.scaffolding.dependencies import (
    DependencyResolution,
    DependencyResolver,
)
from app.codex.scaffolding.templates import ProjectTemplate, TemplateRegistry


ScaffoldStatus = Literal["created", "blocked"]


@dataclass(frozen=True)
class ScaffoldReport:
    status: ScaffoldStatus
    template_name: str
    output_path: str | None
    generated_files: tuple[str, ...]
    missing_inputs: tuple[ArtefactIssue, ...]
    invalid_inputs: tuple[ArtefactIssue, ...]
    assumptions: tuple[str, ...]
    runtime_dependencies: DependencyResolution
    dev_dependencies: DependencyResolution
    errors: tuple[str, ...] = ()
    verification_status: str = "not_run"
    human_approval_required: bool = True


class ScaffoldingEngine:
    def __init__(
        self,
        registry: TemplateRegistry | None = None,
        dependency_resolver: DependencyResolver | None = None,
    ) -> None:
        self._registry = registry or TemplateRegistry()
        self._dependency_resolver = dependency_resolver or DependencyResolver()

    def create_project(
        self,
        artefact_report: ArtefactReport,
        template_name: str = "fullstack",
        output_dir: str | Path | None = None,
    ) -> ScaffoldReport:
        # Validates that this report was sealed by ArtefactInspector.
        CodegenInput.from_report(artefact_report)
        template = self._registry.get(template_name)
        runtime_dependencies = self._dependency_resolver.resolve(
            template.dependencies
        )
        dev_dependencies = self._dependency_resolver.resolve(
            template.dev_dependencies
        )
        workspace = artefact_report.workspace_path.resolve()
        assumptions = self._assumptions(
            artefact_report,
            template_name,
            output_dir,
            runtime_dependencies,
            dev_dependencies,
        )

        if not workspace.exists() or not workspace.is_dir():
            return self._blocked(
                artefact_report,
                template_name,
                assumptions,
                runtime_dependencies,
                dev_dependencies,
                "The inspected workspace is not an existing directory.",
            )

        destination = self._resolve_destination(workspace, output_dir)
        if destination == workspace:
            return self._blocked(
                artefact_report,
                template_name,
                assumptions,
                runtime_dependencies,
                dev_dependencies,
                "Scaffold output must be a child directory of the inspected workspace.",
            )
        try:
            destination.relative_to(workspace)
        except ValueError:
            return self._blocked(
                artefact_report,
                template_name,
                assumptions,
                runtime_dependencies,
                dev_dependencies,
                "Scaffold output must remain inside the inspected workspace.",
            )

        if destination.exists() or destination.is_symlink():
            return self._blocked(
                artefact_report,
                template_name,
                assumptions,
                runtime_dependencies,
                dev_dependencies,
                f"Destination already exists; no files were changed: {destination}",
                output_path=str(destination),
            )

        files = self._render_files(
            template,
            destination.name,
            runtime_dependencies,
            dev_dependencies,
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=".codex-scaffold-",
            dir=destination.parent,
        ) as temporary_directory:
            staging = Path(temporary_directory) / "project"
            staging.mkdir()
            for relative_path, content in files.items():
                file_path = staging.joinpath(*PurePosixPath(relative_path).parts)
                file_path.parent.mkdir(parents=True, exist_ok=True)
                file_path.write_text(content, encoding="utf-8")
            try:
                staging.rename(destination)
            except FileExistsError:
                return self._blocked(
                    artefact_report,
                    template_name,
                    assumptions,
                    runtime_dependencies,
                    dev_dependencies,
                    f"Destination was created concurrently; no files were changed: {destination}",
                    output_path=str(destination),
                )

        return ScaffoldReport(
            status="created",
            template_name=template.name,
            output_path=str(destination),
            generated_files=tuple(sorted(files)),
            missing_inputs=artefact_report.missing,
            invalid_inputs=artefact_report.invalid,
            assumptions=assumptions,
            runtime_dependencies=runtime_dependencies,
            dev_dependencies=dev_dependencies,
        )

    @staticmethod
    def _render_files(
        template: ProjectTemplate,
        project_name: str,
        runtime_dependencies: DependencyResolution,
        dev_dependencies: DependencyResolution,
    ) -> dict[str, str]:
        safe_name = re.sub(r"[^a-z0-9-]+", "-", project_name.lower()).strip("-")
        package_manifest = {
            "name": safe_name or "zral-project",
            "private": True,
            "version": "0.1.0",
            "type": "module",
            "scripts": dict(template.scripts),
            "dependencies": runtime_dependencies.as_dict(),
            "devDependencies": dev_dependencies.as_dict(),
        }
        files = dict(template.files)
        files["package.json"] = json.dumps(
            package_manifest,
            indent=2,
            sort_keys=True,
        ) + "\n"
        return files

    @staticmethod
    def _resolve_destination(
        workspace: Path,
        output_dir: str | Path | None,
    ) -> Path:
        requested = Path(output_dir) if output_dir is not None else Path("codex-project")
        if not requested.is_absolute():
            requested = workspace / requested
        return requested.resolve()

    @staticmethod
    def _assumptions(
        report: ArtefactReport,
        template_name: str,
        output_dir: str | Path | None,
        runtime_dependencies: DependencyResolution,
        dev_dependencies: DependencyResolution,
    ) -> tuple[str, ...]:
        assumptions = [
            (
                f"Template '{template_name}' was selected explicitly."
                if template_name != "fullstack"
                else "The fullstack template is the default when no template is selected."
            ),
            (
                f"Output is placed at '{output_dir}'."
                if output_dir is not None
                else "Output defaults to the inspected workspace's codex-project/ directory."
            ),
            "Templates are generic; inspected artefact contents are not used to invent requirements or implementation details.",
            "Dependency versions are exact template pins; packages are not installed and no lockfile is generated.",
            "Generated files have not been built, tested, security-scanned, or approved.",
        ]
        if report.missing:
            missing_kinds = sorted(
                {issue.kind.value for issue in report.missing if issue.kind is not None}
            )
            assumptions.append(
                "Missing inputs remain unresolved; the scaffold uses only generic template defaults"
                + (f" for: {', '.join(missing_kinds)}." if missing_kinds else ".")
            )
        if report.invalid:
            assumptions.append(
                "Invalid inputs were excluded and were not used to select or modify the template."
            )
        if not runtime_dependencies.dependencies and not dev_dependencies.dependencies:
            assumptions.append("This template has no declared external package dependencies.")
        return tuple(assumptions)

    @staticmethod
    def _blocked(
        report: ArtefactReport,
        template_name: str,
        assumptions: tuple[str, ...],
        runtime_dependencies: DependencyResolution,
        dev_dependencies: DependencyResolution,
        error: str,
        output_path: str | None = None,
    ) -> ScaffoldReport:
        return ScaffoldReport(
            status="blocked",
            template_name=template_name,
            output_path=output_path,
            generated_files=(),
            missing_inputs=report.missing,
            invalid_inputs=report.invalid,
            assumptions=assumptions,
            runtime_dependencies=runtime_dependencies,
            dev_dependencies=dev_dependencies,
            errors=(error,),
        )


def create_project(
    artefact_report: ArtefactReport,
    template_name: str = "fullstack",
    output_dir: str | Path | None = None,
) -> ScaffoldReport:
    return ScaffoldingEngine().create_project(
        artefact_report,
        template_name=template_name,
        output_dir=output_dir,
    )

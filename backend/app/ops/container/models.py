from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.qa.foundation.models import Evidence


ValidationStatus = Literal["passed", "unavailable"]


@dataclass(frozen=True)
class ProjectInspection:
    project_root: Path
    frontend_package_name: str
    frontend_build_script: str
    frontend_entrypoint: str
    frontend_dev_port: int
    frontend_api_base_url: str
    backend_entrypoint: str
    backend_port: int
    api_prefix: str
    backend_requirements: str
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ContainerizationReport:
    project_root: Path
    dockerfile_path: Path
    compose_path: Path
    dockerignore_path: Path
    validation_evidence: Evidence
    dockerfile_lint: ValidationStatus
    hadolint: ValidationStatus
    compose_yaml: ValidationStatus
    compose_cli: ValidationStatus
    warnings: tuple[str, ...]

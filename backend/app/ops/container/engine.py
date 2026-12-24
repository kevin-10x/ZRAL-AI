from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import urlsplit

from app.ops.container.models import (
    ContainerizationReport,
    ProjectInspection,
    ValidationStatus,
)
from app.qa.foundation.models import Evidence

_DOCKERFILE_NAME = "Dockerfile"
_COMPOSE_NAME = "docker-compose.yml"
_DOCKERIGNORE_NAME = ".dockerignore"
_VALIDATION_NAME = "container-validation.json"
_INSTRUCTIONS = {
    "ARG",
    "CMD",
    "COPY",
    "ENV",
    "EXPOSE",
    "FROM",
    "RUN",
    "USER",
    "WORKDIR",
}
_PORT_PATTERN = re.compile(r"\bport\s*:\s*(\d{1,5})\b")
_ENTRY_SCRIPT_PATTERN = re.compile(
    r'<script\b[^>]*\bsrc=["\'](?P<entry>[^"\']+)["\']',
    re.IGNORECASE,
)
_ENV_PATTERN = re.compile(r"^(?P<key>[A-Za-z_][A-Za-z0-9_]*)=(?P<value>.*)$")
_PACKAGE_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
_STAGE_PATTERN = re.compile(
    r"^FROM\s+\S+(?:\s+AS\s+[A-Za-z_][A-Za-z0-9_-]*)?$",
    re.IGNORECASE,
)


class ContainerizationError(ValueError):
    pass


class ContainerizationEngine:
    """Inspect, validate, and write container configs for the supported app shape."""

    def generate(self, project_path: str | Path) -> ContainerizationReport:
        inspection = inspect_project(project_path)
        dockerfile = _render_dockerfile(inspection)
        compose = _render_compose(inspection)
        dockerignore = _render_dockerignore()

        dockerfile_issues = validate_dockerfile(dockerfile)
        if dockerfile_issues:
            raise ContainerizationError(
                "Generated Dockerfile failed deterministic validation: "
                + "; ".join(dockerfile_issues)
            )

        warnings = list(inspection.warnings)
        warnings.append(
            "Docker image builds were not executed; validation covers configuration only."
        )
        hadolint_status, hadolint_output = _run_hadolint(dockerfile)
        if hadolint_status == "unavailable":
            warnings.append(
                "hadolint is unavailable; the built-in deterministic Dockerfile "
                "validator was used."
            )
        compose_yaml_status = _validate_compose_yaml(compose)
        if compose_yaml_status == "unavailable":
            warnings.append(
                "PyYAML is unavailable, so Compose YAML parsing could not run."
            )
        compose_cli_status, compose_cli_output = _run_compose_cli(
            compose,
            inspection.project_root,
        )
        if compose_cli_status == "unavailable":
            warnings.append(
                "Docker Compose validation is unavailable; image builds and "
                "`docker compose config` could not be run."
            )

        outputs = {
            _DOCKERFILE_NAME: dockerfile,
            _COMPOSE_NAME: compose,
            _DOCKERIGNORE_NAME: dockerignore,
        }
        output_paths = {
            name: inspection.project_root / name for name in outputs
        }
        evidence_path = inspection.project_root / _VALIDATION_NAME
        _ensure_outputs_available((*output_paths.values(), evidence_path))

        validation_payload = {
            "project_root": str(inspection.project_root),
            "inspected": {
                "frontend_package": inspection.frontend_package_name,
                "frontend_entrypoint": inspection.frontend_entrypoint,
                "frontend_dev_port": inspection.frontend_dev_port,
                "frontend_api_base_url": inspection.frontend_api_base_url,
                "backend_entrypoint": inspection.backend_entrypoint,
                "backend_port": inspection.backend_port,
                "api_prefix": inspection.api_prefix,
                "backend_requirements": inspection.backend_requirements,
            },
            "files": {
                name: _sha256(contents.encode("utf-8"))
                for name, contents in outputs.items()
            },
            "validation": {
                "dockerfile_static_lint": "passed",
                "hadolint": hadolint_status,
                "hadolint_output": hadolint_output,
                "compose_yaml": compose_yaml_status,
                "compose_cli": compose_cli_status,
                "compose_cli_output": compose_cli_output,
            },
            "warnings": warnings,
        }
        evidence_content = (
            json.dumps(validation_payload, indent=2, sort_keys=True) + "\n"
        )
        _write_outputs(
            {
                **outputs,
                _VALIDATION_NAME: evidence_content,
            },
            inspection.project_root,
        )

        evidence_hash = _sha256(evidence_content.encode("utf-8"))
        evidence = Evidence(
            evidence_id=f"sha256:{evidence_hash}",
            kind="scan-output",
            uri=evidence_path.as_uri(),
            producer="zral-ops-container-validator",
            content_hash=evidence_hash,
        )
        return ContainerizationReport(
            project_root=inspection.project_root,
            dockerfile_path=output_paths[_DOCKERFILE_NAME],
            compose_path=output_paths[_COMPOSE_NAME],
            dockerignore_path=output_paths[_DOCKERIGNORE_NAME],
            validation_evidence=evidence,
            dockerfile_lint="passed",
            hadolint=hadolint_status,
            compose_yaml=compose_yaml_status,
            compose_cli=compose_cli_status,
            warnings=tuple(warnings),
        )


def inspect_project(project_path: str | Path) -> ProjectInspection:
    try:
        root = Path(project_path).resolve(strict=True)
    except OSError as error:
        raise ContainerizationError(f"Project path is unavailable: {error}") from error
    if not root.is_dir():
        raise ContainerizationError("Project path must refer to a directory.")

    frontend_root = root / "frontend"
    backend_root = root / "backend"
    if frontend_root.is_symlink() or backend_root.is_symlink():
        raise ContainerizationError(
            "Frontend and backend project directories cannot be symlinks."
        )
    package_path = frontend_root / "package.json"
    lock_path = frontend_root / "package-lock.json"
    if not _is_regular_file(package_path) or not _is_regular_file(lock_path):
        raise ContainerizationError(
            "Expected frontend/package.json and frontend/package-lock.json."
        )

    try:
        package = json.loads(package_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ContainerizationError(f"Could not read frontend package manifest: {error}") from error
    if not isinstance(package, dict):
        raise ContainerizationError("frontend/package.json must contain an object.")
    package_name = package.get("name")
    scripts = package.get("scripts")
    dependencies = package.get("dependencies", {})
    dev_dependencies = package.get("devDependencies", {})
    if not isinstance(package_name, str) or not _PACKAGE_PATTERN.fullmatch(package_name):
        raise ContainerizationError("frontend/package.json requires a safe package name.")
    if not isinstance(scripts, dict) or not isinstance(scripts.get("build"), str):
        raise ContainerizationError(
            "frontend/package.json must define a build script."
        )
    if not isinstance(scripts.get("preview"), str):
        raise ContainerizationError(
            "frontend/package.json must define a preview script."
        )
    if not isinstance(dependencies, dict) or not isinstance(dev_dependencies, dict):
        raise ContainerizationError("Frontend dependency fields must be JSON objects.")
    if "vite" not in dependencies and "vite" not in dev_dependencies:
        raise ContainerizationError("The supported frontend must use Vite.")

    entrypoint = _frontend_entrypoint(frontend_root)
    vite_config = _first_regular_file(
        frontend_root / name
        for name in ("vite.config.ts", "vite.config.js", "vite.config.mjs")
    )
    if vite_config is None:
        raise ContainerizationError("Could not locate a Vite configuration file.")
    vite_text = _read_text(vite_config, "Vite configuration")
    port_match = _PORT_PATTERN.search(vite_text)
    if port_match is None:
        raise ContainerizationError(
            "Vite does not declare a port; refusing to assume a frontend port."
        )
    frontend_port = _validated_port(port_match.group(1), "Vite")

    frontend_env = _read_env(frontend_root / ".env.example")
    api_base_url = frontend_env.get("VITE_API_BASE_URL")
    if not api_base_url:
        raise ContainerizationError(
            "frontend/.env.example must define VITE_API_BASE_URL."
        )
    parsed_api_url = urlsplit(api_base_url)
    if parsed_api_url.scheme != "http" or not parsed_api_url.hostname:
        raise ContainerizationError(
            "VITE_API_BASE_URL must be an absolute HTTP URL for this local Compose profile."
        )
    api_port = parsed_api_url.port
    if api_port is None:
        raise ContainerizationError(
            "VITE_API_BASE_URL must declare the backend port."
        )
    api_port = _validated_port(str(api_port), "API URL")
    api_prefix = parsed_api_url.path.rstrip("/")
    if not api_prefix.startswith("/"):
        raise ContainerizationError("The API URL must include an absolute path prefix.")

    backend_main = backend_root / "app" / "main.py"
    requirements = backend_root / "requirements.txt"
    backend_config = backend_root / "app" / "core" / "config.py"
    database_module = backend_root / "app" / "core" / "database.py"
    if not all(
        _is_regular_file(path)
        for path in (backend_main, requirements, backend_config, database_module)
    ):
        raise ContainerizationError(
            "Expected backend FastAPI entrypoint, requirements, config, and database modules."
        )
    main_text = _read_text(backend_main, "FastAPI entrypoint")
    if not re.search(r"\bapp\s*=\s*FastAPI\s*\(", main_text):
        raise ContainerizationError(
            "backend/app/main.py does not expose a FastAPI app instance."
        )
    config_text = _read_text(backend_config, "backend settings")
    database_text = _read_text(database_module, "database settings")
    if "database_url" not in config_text or "DATABASE_URL" not in database_text:
        raise ContainerizationError(
            "Backend database configuration was not recognized."
        )
    api_prefix_match = re.search(
        r"""api_v1_prefix\s*:\s*str\s*=\s*["'](?P<prefix>[^"']+)["']""",
        config_text,
    )
    if api_prefix_match is None or api_prefix_match.group("prefix") != api_prefix:
        raise ContainerizationError(
            "Frontend API path does not match backend api_v1_prefix."
        )
    requirement_lines = _read_text(requirements, "backend requirements").splitlines()
    requirement_names = {
        re.split(r"[<=>~!;\[]", line.strip(), maxsplit=1)[0].lower().replace("_", "-")
        for line in requirement_lines
        if line.strip() and not line.lstrip().startswith("#")
    }
    if not {"fastapi", "uvicorn", "psycopg"}.issubset(requirement_names):
        raise ContainerizationError(
            "Backend requirements must include FastAPI, Uvicorn, and psycopg."
        )

    warnings = (
        "The API port is not declared by the FastAPI source; Compose uses the "
        "port advertised by frontend/.env.example.",
        "Vite preview is for local review of a production build, not a production "
        "web-server replacement.",
        "Base images use version tags rather than immutable digests; pin digests "
        "before production use.",
        "Backend requirements do not declare a Python version; the image uses "
        "Python 3.14, matching the workspace runtime.",
    )
    return ProjectInspection(
        project_root=root,
        frontend_package_name=package_name,
        frontend_build_script=scripts["build"],
        frontend_entrypoint=entrypoint,
        frontend_dev_port=frontend_port,
        frontend_api_base_url=api_base_url,
        backend_entrypoint="app.main:app",
        backend_port=api_port,
        api_prefix=api_prefix,
        backend_requirements="backend/requirements.txt",
        warnings=warnings,
    )


def validate_dockerfile(dockerfile: str) -> tuple[str, ...]:
    issues: list[str] = []
    stages: set[str] = set()
    instructions: list[tuple[str, str, int]] = []
    for line_number, raw_line in enumerate(dockerfile.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "\t" in raw_line or raw_line.rstrip().endswith("\\"):
            issues.append(
                f"line {line_number}: tabs and line continuations are not allowed."
            )
            continue
        instruction, separator, argument = line.partition(" ")
        instruction = instruction.upper()
        argument = argument.strip()
        if not separator or instruction not in _INSTRUCTIONS or not argument:
            issues.append(f"line {line_number}: invalid Dockerfile instruction.")
            continue
        instructions.append((instruction, argument, line_number))
        if instruction == "ADD":
            issues.append(f"line {line_number}: use COPY instead of ADD.")
        if instruction == "FROM":
            if not _STAGE_PATTERN.fullmatch(line):
                issues.append(f"line {line_number}: invalid FROM syntax.")
            else:
                match = re.search(r"\s+AS\s+([A-Za-z_][A-Za-z0-9_-]*)$", line, re.I)
                if match is not None:
                    stage = match.group(1).lower()
                    if stage in stages:
                        issues.append(f"line {line_number}: duplicate stage name.")
                    stages.add(stage)
        elif instruction == "EXPOSE":
            port_tokens = argument.split()
            if not port_tokens or any(
                not token.isdigit() or not 1 <= int(token) <= 65535
                for token in port_tokens
            ):
                issues.append(f"line {line_number}: invalid exposed port.")
        elif instruction == "CMD":
            try:
                command = json.loads(argument)
            except json.JSONDecodeError:
                command = None
            if not isinstance(command, list) or not command or not all(
                isinstance(item, str) for item in command
            ):
                issues.append(
                    f"line {line_number}: CMD must use a non-empty JSON exec form."
                )
        elif instruction == "COPY":
            parts = argument.split()
            if len(parts) < 2:
                issues.append(f"line {line_number}: COPY requires source and target.")

    if not instructions or instructions[0][0] != "FROM":
        issues.append("Dockerfile must begin with FROM.")
    required_stages = {"frontend-build", "frontend", "backend"}
    if stages != required_stages:
        issues.append(
            f"Dockerfile stages must be exactly {sorted(required_stages)}."
        )
    if not any(
        instruction == "RUN" and "npm ci" in argument
        for instruction, argument, _ in instructions
    ):
        issues.append("Frontend dependencies must be installed with npm ci.")
    if not any(
        instruction == "USER" and argument == "node"
        for instruction, argument, _ in instructions
    ):
        issues.append("Frontend runtime must use the non-root node user.")
    if not any(
        instruction == "USER" and argument != "root"
        for instruction, argument, _ in instructions
    ):
        issues.append("Backend runtime must use a non-root user.")
    return tuple(issues)


def _render_dockerfile(inspection: ProjectInspection) -> str:
    return f"""FROM node:22-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_API_BASE_URL={inspection.frontend_api_base_url}
ENV VITE_API_BASE_URL=${{VITE_API_BASE_URL}}
RUN npm run build

FROM frontend-build AS frontend
ENV NODE_ENV=production
USER node
EXPOSE 4173
CMD ["npm", "run", "preview", "--", "--host", "0.0.0.0", "--port", "4173"]

FROM python:3.14-slim AS backend
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
COPY backend/app ./app
USER 10001:10001
EXPOSE {inspection.backend_port}
CMD ["uvicorn", "{inspection.backend_entrypoint}", "--host", "0.0.0.0", "--port", "{inspection.backend_port}"]
"""


def _render_compose(inspection: ProjectInspection) -> str:
    return f"""services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: "${{POSTGRES_DB:-zral_ai}}"
      POSTGRES_USER: "${{POSTGRES_USER:-zral_user}}"
      POSTGRES_PASSWORD: "${{POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD before starting Compose}}"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB"]
      interval: 5s
      timeout: 3s
      retries: 10

  api:
    build:
      context: .
      dockerfile: Dockerfile
      target: backend
    environment:
      APP_ENV: "${{APP_ENV:-development}}"
      DATABASE_URL: "${{DATABASE_URL:?Set DATABASE_URL using the Compose db host}}"
      SECRET_KEY: "${{SECRET_KEY:?Set SECRET_KEY before starting Compose}}"
      BACKEND_CORS_ORIGINS: "${{BACKEND_CORS_ORIGINS:-http://localhost:{inspection.frontend_dev_port}}}"
      OPENAI_API_KEY: "${{OPENAI_API_KEY:-}}"
    ports:
      - "${{API_HOST_PORT:-{inspection.backend_port}}}:{inspection.backend_port}"
    depends_on:
      db:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:{inspection.backend_port}{inspection.api_prefix}/health', timeout=2)"]
      interval: 10s
      timeout: 3s
      retries: 5

  web:
    build:
      context: .
      dockerfile: Dockerfile
      target: frontend
      args:
        VITE_API_BASE_URL: "${{VITE_API_BASE_URL:-{inspection.frontend_api_base_url}}}"
    ports:
      - "${{WEB_HOST_PORT:-{inspection.frontend_dev_port}}}:4173"
    depends_on:
      api:
        condition: service_healthy

volumes:
  postgres_data:
"""


def _render_dockerignore() -> str:
    return """**/.env*
**/.git
**/node_modules
**/.venv
**/venv
**/__pycache__
**/.pytest_cache
frontend/dist
"""


def _frontend_entrypoint(frontend_root: Path) -> str:
    index_path = frontend_root / "index.html"
    if not _is_regular_file(index_path):
        raise ContainerizationError("frontend/index.html was not found.")
    match = _ENTRY_SCRIPT_PATTERN.search(_read_text(index_path, "frontend HTML entrypoint"))
    if match is None:
        raise ContainerizationError(
            "frontend/index.html does not declare a module entrypoint."
        )
    entry = match.group("entry").lstrip("/")
    if not entry or ".." in Path(entry).parts:
        raise ContainerizationError("Frontend entrypoint path is unsafe.")
    entry_path = (frontend_root / entry).resolve()
    if not entry_path.is_relative_to(frontend_root.resolve()) or not entry_path.is_file():
        raise ContainerizationError(
            f"Frontend entrypoint '{entry}' does not exist inside frontend/."
        )
    return f"frontend/{entry}"


def _read_env(path: Path) -> dict[str, str]:
    if not _is_regular_file(path):
        raise ContainerizationError(f"Required environment example is missing: {path}.")
    values: dict[str, str] = {}
    for line in _read_text(path, "environment example").splitlines():
        match = _ENV_PATTERN.fullmatch(line.strip())
        if match is not None:
            values[match.group("key")] = match.group("value")
    return values


def _first_regular_file(paths: Iterable[Path]) -> Path | None:
    return next((path for path in paths if _is_regular_file(path)), None)


def _is_regular_file(path: Path) -> bool:
    return not path.is_symlink() and path.is_file()


def _read_text(path: Path, label: str) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ContainerizationError(f"Could not read {label}: {error}") from error


def _validated_port(value: str, source: str) -> int:
    port = int(value)
    if not 1 <= port <= 65535:
        raise ContainerizationError(f"{source} port is outside the valid range.")
    return port


def _run_hadolint(dockerfile: str) -> tuple[ValidationStatus, str]:
    hadolint = shutil.which("hadolint")
    if hadolint is None:
        return "unavailable", ""
    try:
        result = subprocess.run(
            (hadolint, "-"),
            input=dockerfile,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ContainerizationError(f"hadolint could not complete: {error}") from error
    output = "\n".join(
        part.strip() for part in (result.stdout, result.stderr) if part.strip()
    )
    if result.returncode != 0:
        raise ContainerizationError(
            f"hadolint rejected the Dockerfile (exit {result.returncode}): {output}"
        )
    return "passed", output


def _validate_compose_yaml(compose: str) -> ValidationStatus:
    if importlib.util.find_spec("yaml") is None:
        return "unavailable"
    import yaml

    try:
        parsed = yaml.safe_load(compose)
    except yaml.YAMLError as error:
        raise ContainerizationError(f"Generated Compose YAML is invalid: {error}") from error
    services = parsed.get("services") if isinstance(parsed, dict) else None
    if not isinstance(services, dict) or set(services) != {"api", "db", "web"}:
        raise ContainerizationError(
            "Generated Compose YAML is missing the expected api, db, and web services."
        )
    if not isinstance(parsed.get("volumes"), dict) or "postgres_data" not in parsed["volumes"]:
        raise ContainerizationError("Generated Compose YAML is missing database storage.")
    for service_name, target in (("api", "backend"), ("web", "frontend")):
        build = services[service_name].get("build")
        if not isinstance(build, dict) or build.get("target") != target:
            raise ContainerizationError(
                f"Compose service '{service_name}' has an invalid Docker build target."
            )
    if services["db"].get("ports"):
        raise ContainerizationError("The database must not publish a host port by default.")
    return "passed"


def _run_compose_cli(
    compose: str,
    project_root: Path,
) -> tuple[ValidationStatus, str]:
    docker = shutil.which("docker")
    if docker is None:
        return "unavailable", ""
    try:
        version = subprocess.run(
            (docker, "compose", "version"),
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ContainerizationError(
            f"Docker Compose capability check failed: {error}"
        ) from error
    if version.returncode != 0:
        return "unavailable", (version.stderr or version.stdout).strip()

    validation_file: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=".compose-validation-",
            suffix=".yml",
            dir=project_root,
            delete=False,
        ) as output:
            validation_file = Path(output.name)
            output.write(compose)
        environment = {
            **os.environ,
            "POSTGRES_PASSWORD": "validation-only-not-a-secret",
            "DATABASE_URL": (
                "postgresql+psycopg://validation:validation@db:5432/zral_ai"
            ),
            "SECRET_KEY": "validation-only-not-a-secret",
        }
        result = subprocess.run(
            (docker, "compose", "-f", str(validation_file), "config", "--quiet"),
            cwd=project_root,
            env=environment,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ContainerizationError(
            f"Docker Compose validation could not complete: {error}"
        ) from error
    finally:
        if validation_file is not None:
            try:
                validation_file.unlink()
            except OSError as error:
                raise ContainerizationError(
                    f"Could not remove temporary Compose validation file: {error}"
                ) from error
    output = "\n".join(
        part.strip() for part in (result.stdout, result.stderr) if part.strip()
    )
    if result.returncode != 0:
        raise ContainerizationError(
            f"Docker Compose rejected the generated config "
            f"(exit {result.returncode}): {output}"
        )
    return "passed", output


def _ensure_outputs_available(paths: tuple[Path, ...]) -> None:
    existing = tuple(str(path) for path in paths if path.exists() or path.is_symlink())
    if existing:
        raise ContainerizationError(
            "Refusing to overwrite existing container outputs: " + ", ".join(existing)
        )


def _write_outputs(contents: dict[str, str], root: Path) -> None:
    created: list[Path] = []
    try:
        for name, content in contents.items():
            path = root / name
            with path.open("x", encoding="utf-8", newline="\n") as output:
                created.append(path)
                output.write(content)
    except OSError as error:
        cleanup_errors: list[str] = []
        for path in reversed(created):
            try:
                path.unlink()
            except OSError as cleanup_error:
                cleanup_errors.append(f"{path}: {cleanup_error}")
        details = (
            f" Cleanup also failed for: {'; '.join(cleanup_errors)}."
            if cleanup_errors
            else ""
        )
        raise ContainerizationError(
            f"Could not write container outputs: {error}.{details}"
        ) from error


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()

import hashlib
import json
from pathlib import Path

import pytest

from app.ops.container import (
    ContainerizationEngine,
    ContainerizationError,
    inspect_project,
)
from app.ops.container.engine import validate_dockerfile


def _project(root: Path) -> Path:
    frontend = root / "frontend"
    backend = root / "backend"
    (frontend / "src").mkdir(parents=True)
    (backend / "app" / "core").mkdir(parents=True)
    (frontend / "package.json").write_text(
        json.dumps(
            {
                "name": "sample-frontend",
                "scripts": {
                    "build": "vite build",
                    "preview": "vite preview",
                },
                "dependencies": {"react": "^18.0.0"},
                "devDependencies": {"vite": "^6.0.0"},
            }
        ),
        encoding="utf-8",
    )
    (frontend / "package-lock.json").write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
    (frontend / "index.html").write_text(
        '<div id="root"></div><script type="module" src="/src/main.tsx"></script>\n',
        encoding="utf-8",
    )
    (frontend / "src" / "main.tsx").write_text("export {};\n", encoding="utf-8")
    (frontend / "vite.config.ts").write_text(
        "export default { server: { port: 5173 } };\n",
        encoding="utf-8",
    )
    (frontend / ".env.example").write_text(
        "VITE_API_BASE_URL=http://localhost:8000/api/v1\n",
        encoding="utf-8",
    )
    (backend / "requirements.txt").write_text(
        "fastapi>=0.115\nuvicorn[standard]>=0.32\npsycopg[binary]>=3.2\n",
        encoding="utf-8",
    )
    (backend / "app" / "main.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n",
        encoding="utf-8",
    )
    (backend / "app" / "core" / "config.py").write_text(
        'database_url: str = ""\napi_v1_prefix: str = "/api/v1"\n',
        encoding="utf-8",
    )
    (backend / "app" / "core" / "database.py").write_text(
        'if not settings.database_url:\n    raise RuntimeError("DATABASE_URL")\n',
        encoding="utf-8",
    )
    return root


def test_inspection_discovers_manifest_entrypoints_and_ports(tmp_path: Path) -> None:
    project = _project(tmp_path / "sample")

    inspection = inspect_project(project)

    assert inspection.frontend_package_name == "sample-frontend"
    assert inspection.frontend_entrypoint == "frontend/src/main.tsx"
    assert inspection.frontend_dev_port == 5173
    assert inspection.frontend_api_base_url == "http://localhost:8000/api/v1"
    assert inspection.backend_entrypoint == "app.main:app"
    assert inspection.backend_port == 8000
    assert inspection.api_prefix == "/api/v1"


def test_container_configs_are_validated_before_writing(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path / "sample")

    report = ContainerizationEngine().generate(project)

    dockerfile = (project / "Dockerfile").read_text(encoding="utf-8")
    compose = (project / "docker-compose.yml").read_text(encoding="utf-8")
    validation = project / "container-validation.json"
    evidence_bytes = validation.read_bytes()
    validation_payload = json.loads(evidence_bytes)

    assert validate_dockerfile(dockerfile) == ()
    assert report.dockerfile_lint == "passed"
    assert report.validation_evidence.content_hash == hashlib.sha256(
        evidence_bytes
    ).hexdigest()
    assert validation_payload["validation"]["dockerfile_static_lint"] == "passed"
    assert "npm ci" in dockerfile
    assert "USER node" in dockerfile
    assert "USER 10001:10001" in dockerfile
    assert "POSTGRES_PASSWORD: \"${POSTGRES_PASSWORD:?" in compose
    assert "SECRET_KEY: \"${SECRET_KEY:?" in compose
    assert "postgresql+psycopg://zral_user:change_me" not in compose
    assert (project / ".dockerignore").is_file()
    assert report.validation_evidence.kind == "scan-output"


def test_invalid_dockerfile_is_rejected_without_writing_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = _project(tmp_path / "sample")
    monkeypatch.setattr(
        "app.ops.container.engine._render_dockerfile",
        lambda inspection: (
            f"FROM node:22-alpine AS {inspection.project_root.name}\n"
            "CMD npm start\n"
        ),
    )

    with pytest.raises(ContainerizationError, match="failed deterministic validation"):
        ContainerizationEngine().generate(project)

    assert not (project / "Dockerfile").exists()
    assert not (project / "docker-compose.yml").exists()


def test_generation_refuses_to_overwrite_existing_container_files(
    tmp_path: Path,
) -> None:
    project = _project(tmp_path / "sample")
    dockerfile = project / "Dockerfile"
    dockerfile.write_text("custom configuration\n", encoding="utf-8")

    with pytest.raises(ContainerizationError, match="Refusing to overwrite"):
        ContainerizationEngine().generate(project)

    assert dockerfile.read_text(encoding="utf-8") == "custom configuration\n"
    assert not (project / "docker-compose.yml").exists()


def test_inspection_rejects_missing_or_unsafe_ports(tmp_path: Path) -> None:
    project = _project(tmp_path / "sample")
    (project / "frontend" / "vite.config.ts").write_text(
        "export default { server: {} };\n",
        encoding="utf-8",
    )

    with pytest.raises(ContainerizationError, match="does not declare a port"):
        inspect_project(project)

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi import HTTPException

from app.core import security
from app.core.config import settings
from app.dependencies.auth import get_current_user, require_workspace_role
from app.models.entities import WorkspaceMember, WorkspaceRole
from app.schemas.auth import RegisterRequest


def test_argon2_password_hash_is_not_plaintext() -> None:
    password = "correct horse battery staple"
    password_hash = security.hash_password(password)
    assert password_hash != password
    assert password_hash.startswith("$argon2")
    assert security.verify_password(password, password_hash)
    assert not security.verify_password("wrong password", password_hash)


def test_access_token_contains_uuid_subject_and_decodes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "test-secret-that-is-at-least-32-bytes")
    user_id = uuid4()
    token, expires_in = security.create_access_token(user_id)
    assert expires_in == settings.access_token_expire_minutes * 60
    assert security.decode_access_token(token) == user_id


def test_expired_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "test-secret-that-is-at-least-32-bytes")
    token = jwt.encode({"sub": str(uuid4()), "type": "access", "exp": datetime.now(UTC) - timedelta(minutes=1)}, settings.secret_key, algorithm=settings.jwt_algorithm)
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_access_token(token)


def test_invalid_bearer_token_returns_401() -> None:
    with pytest.raises(HTTPException) as error:
        get_current_user("not-a-token", object())  # type: ignore[arg-type]
    assert error.value.status_code == 401


def test_workspace_role_dependency_rejects_insufficient_role() -> None:
    member = WorkspaceMember(role=WorkspaceRole.VIEWER)
    dependency = require_workspace_role(WorkspaceRole.OWNER)
    with pytest.raises(HTTPException) as error:
        dependency(member)
    assert error.value.status_code == 403


def test_registration_schema_rejects_weak_password() -> None:
    with pytest.raises(ValueError):
        RegisterRequest(full_name="Test User", email="test@example.com", password="short")

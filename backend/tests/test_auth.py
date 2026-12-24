from datetime import UTC, datetime
import os
from typing import Any
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import ValidationError
from sqlalchemy import String, cast, select, text
from sqlalchemy.orm import Session
from sqlalchemy import create_engine

from app.api.v1.routes.auth import login, logout, register, token
from app.core import security
from app.core.config import settings
from app.dependencies.auth import get_current_user
from app.main import app
from app.models.entities import User, Workspace, WorkspaceMember, WorkspaceRole, WorkspaceType
from app.schemas.auth import LoginRequest, RegisterRequest, UserResponse
from app.services.auth_service import register_user


class MemorySession:
    """Small session double for exercising registration without a live database."""

    def __init__(self, *, fail_commit: bool = False) -> None:
        self.users: list[User] = []
        self.workspaces: list[Workspace] = []
        self.memberships: list[WorkspaceMember] = []
        self.pending: list[Any] = []
        self.fail_commit = fail_commit
        self.rollback_count = 0

    def scalar(self, statement: Any) -> User | None:
        del statement
        return self.users[0] if self.users else None

    def add_all(self, objects: list[Any]) -> None:
        self.pending.extend(objects)

    def flush(self) -> None:
        now = datetime.now(UTC)
        for item in self.pending:
            if item.id is None:
                item.id = uuid4()
            if isinstance(item, User | Workspace):
                item.created_at = now
                item.updated_at = now
            if isinstance(item, User):
                item.is_active = True

    def refresh(self, instance: Any) -> None:
        del instance

    def commit(self) -> None:
        if self.fail_commit:
            raise RuntimeError("simulated database failure")
        for item in self.pending:
            if isinstance(item, User):
                self.users.append(item)
            elif isinstance(item, Workspace):
                self.workspaces.append(item)
            elif isinstance(item, WorkspaceMember):
                self.memberships.append(item)
        self.pending.clear()

    def rollback(self) -> None:
        self.rollback_count += 1
        self.pending.clear()


def payload() -> RegisterRequest:
    return RegisterRequest(full_name="Test User", email="test@example.com", password="strong password 123")


def test_successful_registration_creates_user_personal_workspace_and_owner_membership() -> None:
    db = MemorySession()

    user = register(payload(), db)  # type: ignore[arg-type]

    assert user.email == "test@example.com"
    assert user.password_hash.startswith("$argon2")
    assert security.verify_password("strong password 123", user.password_hash)
    assert len(db.users) == len(db.workspaces) == len(db.memberships) == 1
    assert db.workspaces[0].workspace_type is WorkspaceType.PERSONAL
    assert db.memberships[0].role is WorkspaceRole.OWNER
    assert db.memberships[0].user is user
    response = UserResponse.model_validate(user)
    assert "password_hash" not in response.model_dump()


def test_duplicate_email_returns_409() -> None:
    db = MemorySession()
    register(payload(), db)  # type: ignore[arg-type]

    with pytest.raises(HTTPException) as error:
        register(payload(), db)  # type: ignore[arg-type]

    assert error.value.status_code == 409
    assert error.value.detail == "An account with this email already exists"


def test_invalid_email_is_rejected_by_request_schema() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(full_name="Test User", email="not-an-email", password="strong password 123")


def test_weak_password_is_rejected_by_request_schema() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(full_name="Test User", email="test@example.com", password="short")


def test_registration_rolls_back_and_returns_generic_error_on_database_failure() -> None:
    db = MemorySession(fail_commit=True)

    with pytest.raises(HTTPException) as error:
        register(payload(), db)  # type: ignore[arg-type]

    assert error.value.status_code == 500
    assert error.value.detail == "Registration could not be completed"
    assert db.rollback_count == 1
    assert db.users == db.workspaces == db.memberships == []
    assert db.pending == []


def test_login_after_registration_and_returned_token_authenticate_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "test-secret-that-is-at-least-32-bytes")
    db = MemorySession()
    registered = register(payload(), db)  # type: ignore[arg-type]

    token_response = login(LoginRequest(email="TEST@example.com", password="strong password 123"), db)  # type: ignore[arg-type]
    current_user = get_current_user(token_response.access_token, db)  # type: ignore[arg-type]

    assert token_response.token_type == "bearer"
    assert security.decode_access_token(token_response.access_token) == registered.id
    assert current_user.id == registered.id


def test_form_token_login_uses_username_as_email_and_authenticates_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "test-secret-that-is-at-least-32-bytes")
    db = MemorySession()
    registered = register(payload(), db)  # type: ignore[arg-type]

    token_response = token(OAuth2PasswordRequestForm(username="TEST@example.com", password="strong password 123"), db)  # type: ignore[arg-type]
    current_user = get_current_user(token_response.access_token, db)  # type: ignore[arg-type]

    assert token_response.token_type == "bearer"
    assert security.decode_access_token(token_response.access_token) == registered.id
    assert current_user.id == registered.id


def test_form_token_login_rejects_invalid_credentials() -> None:
    db = MemorySession()
    register(payload(), db)  # type: ignore[arg-type]

    with pytest.raises(HTTPException) as error:
        token(OAuth2PasswordRequestForm(username="test@example.com", password="wrong password"), db)  # type: ignore[arg-type]

    assert error.value.status_code == 401
    assert error.value.headers == {"WWW-Authenticate": "Bearer"}


def test_oauth2_openapi_scheme_points_to_form_token_endpoint() -> None:
    scheme = app.openapi()["components"]["securitySchemes"]["OAuth2PasswordBearer"]

    assert scheme["flows"]["password"]["tokenUrl"] == "/api/v1/auth/token"


def test_logout_remains_client_side_token_disposal() -> None:
    response = logout(User(id=uuid4()))

    assert response.message == "Logout acknowledged; dispose of the bearer token on the client"


def test_database_failure_rolls_back_without_becoming_duplicate_email() -> None:
    class BrokenSession(MemorySession):
        def flush(self) -> None:
            raise RuntimeError("unrelated constraint failure")

    db = BrokenSession()
    with pytest.raises(RuntimeError, match="unrelated constraint failure"):
        register_user(db, payload())  # type: ignore[arg-type]
    assert db.rollback_count == 1


def test_workspace_type_sqlalchemy_enum_persists_python_values() -> None:
    enum_type = Workspace.__table__.c.workspace_type.type
    assert enum_type.enums == [member.value for member in WorkspaceType]
    assert enum_type.enums == ["personal", "team"]


@pytest.fixture
def postgres_test_session():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    engine = create_engine(database_url, pool_pre_ping=True)
    with engine.connect() as connection:
        outer_transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()
            if outer_transaction.is_active:
                outer_transaction.rollback()
    engine.dispose()


def test_postgres_workspace_type_enum_round_trip(postgres_test_session: Session) -> None:
    db = postgres_test_session
    labels = db.execute(
        text("SELECT e.enumlabel FROM pg_type t JOIN pg_enum e ON t.oid = e.enumtypid WHERE t.typname = 'workspace_type' ORDER BY e.enumsortorder")
    ).scalars().all()
    assert labels == [member.value for member in WorkspaceType]

    workspaces = [Workspace(name=f"enum-{member.value}", workspace_type=member) for member in WorkspaceType]
    db.add_all(workspaces)
    db.flush()

    persisted_labels = db.execute(
        select(cast(Workspace.workspace_type, String)).where(Workspace.id.in_([workspace.id for workspace in workspaces])).order_by(Workspace.name)
    ).scalars().all()
    assert persisted_labels == ["personal", "team"]
    assert db.scalars(select(Workspace.workspace_type).where(Workspace.id.in_([workspace.id for workspace in workspaces]))).all() == list(WorkspaceType)


def test_postgres_registration_creates_user_personal_workspace_and_owner_membership(postgres_test_session: Session) -> None:
    db = postgres_test_session
    registration = RegisterRequest(full_name="Postgres Test", email=f"{uuid4()}@example.com", password="strong password 123")

    user = register_user(db, registration)

    workspace = db.scalar(select(Workspace).where(Workspace.name == "Postgres Test's Workspace"))
    assert workspace is not None
    assert workspace.workspace_type is WorkspaceType.PERSONAL
    membership = db.scalar(select(WorkspaceMember).where(WorkspaceMember.user_id == user.id, WorkspaceMember.workspace_id == workspace.id))
    assert membership is not None
    assert membership.role is WorkspaceRole.OWNER

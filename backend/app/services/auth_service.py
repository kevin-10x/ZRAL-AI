import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.entities import User, Workspace, WorkspaceMember, WorkspaceRole, WorkspaceType
from app.schemas.auth import RegisterRequest

logger = logging.getLogger(__name__)


class DuplicateEmailError(Exception):
    """Raised when registration would reuse an existing email."""


def register_user(db: Session, payload: RegisterRequest) -> User:
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise DuplicateEmailError()

    user = User(full_name=payload.full_name.strip(), email=email, password_hash=hash_password(payload.password))
    workspace = Workspace(name=f"{payload.full_name.strip()}'s Workspace", workspace_type=WorkspaceType.PERSONAL)
    membership = WorkspaceMember(workspace=workspace, user=user, role=WorkspaceRole.OWNER)
    stage = "add records"
    try:
        db.add_all([user, workspace, membership])
        # Flush inside the transaction so generated UUIDs and server defaults are
        # available for the response before the atomic commit.
        stage = "flush records"
        db.flush()
        stage = "refresh user"
        db.refresh(user)
        stage = "commit records"
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_duplicate_email_error(exc):
            raise DuplicateEmailError() from exc
        logger.error("Registration failed during %s (error_type=%s)", stage, type(exc).__name__)
        raise
    except Exception as exc:
        db.rollback()
        logger.error("Registration failed during %s (error_type=%s)", stage, type(exc).__name__)
        raise
    return user


def _is_duplicate_email_error(exc: IntegrityError) -> bool:
    """Recognize only the users.email unique constraint as a duplicate email."""
    diagnostic = getattr(exc.orig, "diag", None)
    constraint_name = getattr(diagnostic, "constraint_name", None)
    if constraint_name in {"ix_users_email", "users_email_key"}:
        return True
    # Keep support for drivers that expose only the original error text.
    message = str(exc.orig).lower()
    return "users.email" in message and ("unique" in message or "duplicate" in message)


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None or not verify_password(password, user.password_hash) or not user.is_active:
        return None
    return user

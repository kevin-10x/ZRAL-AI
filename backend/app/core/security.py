from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash

from app.core.config import settings

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def create_access_token(subject: UUID) -> tuple[str, int]:
    if not settings.secret_key:
        raise RuntimeError("SECRET_KEY is not configured")
    expires_in = settings.access_token_expire_minutes * 60
    now = datetime.now(UTC)
    payload = {"sub": str(subject), "type": "access", "iat": now, "exp": now + timedelta(seconds=expires_in)}
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str) -> UUID:
    if not settings.secret_key:
        raise InvalidTokenError("JWT secret is not configured")
    payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm], options={"require": ["sub", "exp"]})
    if payload.get("type") != "access":
        raise InvalidTokenError("Invalid token type")
    try:
        return UUID(str(payload["sub"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise InvalidTokenError("Invalid token subject") from exc

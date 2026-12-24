import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token
from app.dependencies.auth import get_current_user
from app.models.entities import User
from app.schemas.auth import LoginRequest, LogoutResponse, RegisterRequest, TokenResponse, UserResponse
from app.services.auth_service import DuplicateEmailError, authenticate_user, register_user

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Annotated[Session, Depends(get_db)]) -> User:
    try:
        return register_user(db, payload)
    except DuplicateEmailError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists") from None
    except Exception as exc:
        # Do not include request data or exception text: database exceptions can
        # contain SQL parameters. The error class gives operators a safe signal.
        logger.error("Registration failed (error_type=%s)", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Registration could not be completed") from None


@router.post("/login", response_model=TokenResponse, summary="JSON login")
def login(payload: LoginRequest, db: Annotated[Session, Depends(get_db)]) -> TokenResponse:
    return _issue_token(db, str(payload.email), payload.password)


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="OAuth2 form login",
    description="Accepts OAuth2 password form data. Send the account email in the `username` field.",
)
def token(form_data: Annotated[OAuth2PasswordRequestForm, Depends()], db: Annotated[Session, Depends(get_db)]) -> TokenResponse:
    return _issue_token(db, form_data.username, form_data.password)


def _issue_token(db: Session, email: str, password: str) -> TokenResponse:
    user = authenticate_user(db, email, password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})
    try:
        token, expires_in = create_access_token(user.id)
    except RuntimeError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication service is unavailable") from None
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.get("/me", response_model=UserResponse)
def me(current_user: Annotated[User, Depends(get_current_user)]) -> User:
    return current_user


@router.post("/logout", response_model=LogoutResponse)
def logout(current_user: Annotated[User, Depends(get_current_user)]) -> LogoutResponse:
    # JWTs are stateless in Phase 1.3. The client must dispose of its bearer token.
    return LogoutResponse(message="Logout acknowledged; dispose of the bearer token on the client")

from typing import Annotated

import z3
from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies.auth import get_current_user
from app.models.entities import User
from app.schemas.verification import (
    FormalVerificationRequest,
    FormalVerificationResponse,
)
from app.services.formal_verification import verify_formal_spec


router = APIRouter(tags=["formal verification"])


@router.post("/verify", response_model=FormalVerificationResponse)
def verify_specification(
    payload: FormalVerificationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
) -> FormalVerificationResponse:
    del current_user
    try:
        return verify_formal_spec(payload)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from None
    except z3.Z3Exception:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Formal constraints contain incompatible expression types",
        ) from None

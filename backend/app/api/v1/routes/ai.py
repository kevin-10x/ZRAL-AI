import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.requirements_agent import RequirementsAgent
from app.core.database import get_db
from app.core.config import settings
from app.dependencies.auth import get_current_user
from app.dependencies.project import get_project_access
from app.models.entities import Requirement, User, WorkspaceRole
from app.schemas.requirements import RequirementResponse, RequirementsGenerateRequest, RequirementsGenerationResponse
from app.schemas.uiux import UIUXGenerationRequest, UIUXGenerationResponse
from app.services.ai.exceptions import AIAuthenticationError, AIConfigurationError, AIInvalidResponseError, AIRateLimitError, AITimeoutError, AIUnavailableError
from app.services.uiux_service import (
    NoApprovedUIUXRequirementsError,
    UIUXValidationError,
    generate_uiux_designs,
)

router = APIRouter(prefix="/ai", tags=["AI"])
logger = logging.getLogger(__name__)


@router.get("/status")
def provider_status(_: Annotated[User, Depends(get_current_user)]) -> dict:
    """Report actual configuration rather than showing speculative AI readiness."""
    return {
        "provider": "openai",
        "configured": bool(settings.openai_api_key),
        "model": settings.openai_model if settings.openai_api_key else "Offline",
    }



@router.post("/requirements/generate", response_model=RequirementsGenerationResponse, status_code=status.HTTP_201_CREATED)
async def generate_requirements(
    payload: RequirementsGenerateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RequirementsGenerationResponse:
    access = get_project_access(payload.project_id, current_user, db)
    if access.member.role not in {WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot generate requirements")
    try:
        run, generated = await RequirementsAgent().generate(db, access.project, current_user.id, payload.idea)
        requirements = db.scalars(select(Requirement).where(Requirement.agent_run_id == run.id).order_by(Requirement.requirement_code)).all()
        return RequirementsGenerationResponse(
            agent_run=run,
            project_summary=generated.project_summary,
            requirements=[RequirementResponse.model_validate(requirement) for requirement in requirements],
            ambiguities=generated.ambiguities,
            clarification_questions=generated.clarification_questions,
            technical_risks=generated.technical_risks,
            recommendations=generated.recommendations,
            assumptions=generated.assumptions,
        )
    except AIConfigurationError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="AI generation is not configured") from None
    except AIAuthenticationError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI provider authentication failed") from None
    except AIRateLimitError:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="AI provider rate limit reached") from None
    except AITimeoutError:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="AI provider timed out") from None
    except AIUnavailableError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="AI provider is unavailable") from None
    except AIInvalidResponseError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI provider returned an invalid response") from None
    except SQLAlchemyError:
        logger.error("Requirements generation persistence failed (error_type=SQLAlchemyError)")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Requirements could not be saved") from None
    except Exception as exc:
        logger.error("Requirements generation failed (error_type=%s)", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Requirements generation failed") from None


@router.post(
    "/uiux/generate",
    response_model=UIUXGenerationResponse,
)
async def generate_uiux(
    payload: UIUXGenerationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UIUXGenerationResponse:
    access = get_project_access(payload.project_id, current_user, db)
    if access.member.role not in {WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot generate UI/UX designs")
    try:
        return await generate_uiux_designs(db, access.project, current_user.id, payload)
    except NoApprovedUIUXRequirementsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None
    except LookupError as exc:
        resource = "Architecture" if str(exc) == "architecture" else "Design system"
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{resource} not found in this project") from None
    except UIUXValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.result.model_dump(mode="json"),
        ) from None
    except AIConfigurationError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="AI generation is not configured") from None
    except AIAuthenticationError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI provider authentication failed") from None
    except AIRateLimitError:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="AI provider rate limit or quota reached") from None
    except AITimeoutError:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="AI provider timed out") from None
    except AIUnavailableError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="AI provider is unavailable") from None
    except AIInvalidResponseError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="AI provider returned an invalid response") from None
    except SQLAlchemyError:
        db.rollback()
        logger.error("UI/UX generation persistence failed (error_type=SQLAlchemyError)")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="UI/UX designs could not be saved") from None
    except Exception as exc:
        logger.error("UI/UX generation failed (error_type=%s)", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="UI/UX generation failed") from None

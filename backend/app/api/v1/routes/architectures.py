import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.project import get_project_access
from app.agents.architecture_agent import NoApprovedRequirementsError
from app.models.entities import User, WorkspaceRole
from app.schemas.architectures import ArchitectureAgentRunResponse, ArchitectureGenerationRequest, ArchitectureGenerationResponse
from app.services.ai.exceptions import AIAuthenticationError, AIConfigurationError, AIInvalidResponseError, AIRateLimitError, AITimeoutError, AIUnavailableError
from app.services.architecture_service import ArchitectureValidationError, generate_architecture

router = APIRouter(prefix="/ai", tags=["AI architecture"])
logger = logging.getLogger(__name__)
EDIT_ROLES = {WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR}


@router.post("/architectures/generate", response_model=ArchitectureGenerationResponse, status_code=status.HTTP_201_CREATED)
async def generate(
    payload: ArchitectureGenerationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ArchitectureGenerationResponse:
    access = get_project_access(payload.project_id, current_user, db)
    if access.member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot generate architectures")
    try:
        architecture, generated, validation, run = await generate_architecture(
            db, access.project, current_user.id, payload.architecture_name
        )
        return ArchitectureGenerationResponse(
            architecture_id=architecture.id,
            project_id=architecture.project_id,
            architecture_name=generated.architecture_name,
            architecture_pattern=generated.architecture_pattern,
            specification=generated,
            components=generated.components,
            validation_results=validation,
            requirement_traceability=generated.requirement_traceability,
            assumptions=generated.assumptions,
            technical_risks=generated.technical_risks,
            unresolved_decisions=generated.unresolved_decisions,
            agent_run=ArchitectureAgentRunResponse.model_validate(run),
            status=architecture.status,
        )
    except ArchitectureValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.result.model_dump(mode="json")) from None
    except NoApprovedRequirementsError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None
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
        logger.error("Architecture generation persistence failed (error_type=SQLAlchemyError)")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Architecture could not be saved") from None
    except Exception as exc:
        db.rollback()
        logger.error("Architecture generation failed (error_type=%s)", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Architecture generation failed") from None

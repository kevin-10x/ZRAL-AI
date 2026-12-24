import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.project import get_project_access
from app.models.entities import User, WorkspaceRole
from app.schemas.uml import DiagramVersionResponse, UMLAgentRunResponse, UMLDiagramGenerationRequest, UMLDiagramGenerationResponse, UMLDiagramValidationRequest, UMLDiagramValidationResponse
from app.services.ai.exceptions import AIAuthenticationError, AIConfigurationError, AIInvalidResponseError, AIRateLimitError, AITimeoutError, AIUnavailableError
from app.services.uml_service import UMLValidationError, generate_uml_diagram, list_diagram_versions, validate_saved_diagram
from app.services.design_service import get_diagram

router = APIRouter(tags=["UML diagrams"])
logger = logging.getLogger(__name__)
EDIT_ROLES = {WorkspaceRole.OWNER, WorkspaceRole.ADMIN, WorkspaceRole.EDITOR}


@router.post("/ai/diagrams/generate", response_model=UMLDiagramGenerationResponse, status_code=status.HTTP_201_CREATED)
async def generate_diagram(
    payload: UMLDiagramGenerationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UMLDiagramGenerationResponse:
    access = get_project_access(payload.project_id, current_user, db)
    if access.member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot generate diagrams")
    try:
        diagram, output, validation, run = await generate_uml_diagram(
            db, access.project, payload.architecture_id, current_user.id, payload.diagram_type, payload.title, payload.description
        )
        return UMLDiagramGenerationResponse(
            diagram_id=diagram.id,
            project_id=diagram.project_id,
            architecture_id=payload.architecture_id,
            diagram_type=diagram.diagram_type,
            title=diagram.name,
            specification=output,
            mermaid_source=diagram.mermaid_source or "",
            validation_results=validation,
            version=diagram.version,
            status=diagram.status,
            agent_run=UMLAgentRunResponse.model_validate(run),
        )
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Architecture not found in this project") from None
    except ValueError as exc:
        if isinstance(exc, UMLValidationError):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.result.model_dump(mode="json")) from None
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
        logger.error("UML generation persistence failed (error_type=SQLAlchemyError)")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Diagram could not be saved") from None
    except Exception as exc:
        db.rollback()
        logger.error("UML generation failed (error_type=%s)", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Diagram generation failed") from None


@router.post("/diagrams/{diagram_id}/validate", response_model=UMLDiagramValidationResponse)
def validate_diagram(
    diagram_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: UMLDiagramValidationRequest | None = None,
) -> UMLDiagramValidationResponse:
    diagram = get_diagram(db, diagram_id)
    if diagram is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagram not found")
    access = get_project_access(diagram.project_id, current_user, db)
    if access.member.role not in EDIT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Viewers cannot validate diagrams")
    result = validate_saved_diagram(db, diagram, payload.specification if payload is not None else None)
    if payload is None:
        diagram.validation_results = [result.model_dump(mode="json")]
        db.commit()
    return UMLDiagramValidationResponse(diagram_id=diagram.id, validation_results=result)


@router.get("/diagrams/{diagram_id}/versions", response_model=list[DiagramVersionResponse])
def get_diagram_versions(
    diagram_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[DiagramVersionResponse]:
    diagram = get_diagram(db, diagram_id)
    if diagram is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Diagram not found")
    get_project_access(diagram.project_id, current_user, db)
    return list_diagram_versions(db, diagram.id)

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.core.database import check_database_connection
from app.schemas.health import HealthResponse, RootResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse | JSONResponse:
    database_available = check_database_connection()
    if not database_available:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": "unavailable", "version": "0.1.0"},
        )
    return HealthResponse(status="ok", database="available", version="0.1.0")


@router.get("/", response_model=RootResponse)
def api_root() -> RootResponse:
    return RootResponse(name="Zral AI API", version="v1", message="Engineering intelligence API is ready")

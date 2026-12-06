from datetime import datetime

from fastapi import APIRouter, Request

from app.core.constants import API_VERSION
from app.schemas.chat import HealthResponse

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["health"],
    summary="Health check endpoint",
    description="Returns the health status of the API service",
)
async def health_check(request: Request) -> HealthResponse:
    is_ready = getattr(request.app.state, "ready", True)
    status_text = "healthy" if is_ready else "starting"
    return HealthResponse(
        status=status_text,
        timestamp=datetime.utcnow(),
        version=API_VERSION,
    )

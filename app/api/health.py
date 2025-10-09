"""
Health check and utility API endpoints.
"""
from fastapi import APIRouter
from app.models.schemas import HealthResponse, RootResponse

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/", response_model=RootResponse)
async def root():
    """Root endpoint - health check and API information."""
    return RootResponse(
        message="Feed Formulator API is running",
        status="healthy"
    )


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint for monitoring and deployment."""
    return HealthResponse(
        status="healthy",
        service="feed-formulator-api"
    )

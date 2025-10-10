"""
Main FastAPI application entry point.
Refactored for modularity and scalability.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging_config import logger
from app.api import api_router

# Initialize FastAPI app
app = FastAPI(
    title=settings.API_TITLE,
    description=settings.API_DESCRIPTION,
    version=settings.API_VERSION,
    # Serve API documentation under the new API prefix instead of legacy '/docs'
    docs_url=("/api/v1/docs" if settings.DEBUG else None),
    redoc_url=("/api/v1/redoc" if settings.DEBUG else None)
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(api_router)

# Legacy endpoints removed. Use the versioned API under /api/v1/ instead.


# Legacy redirects removed — use the versioned API under /api/v1/ for docs and endpoints.


@app.get("/health", include_in_schema=False)
async def legacy_health_check():
    """Lightweight health check at legacy path for platform health probes.

    This exists to support deployment platforms (Render) that probe `/health`.
    The versioned health endpoint is available at `/api/v1/health`.
    """
    return {"status": "healthy", "service": "feed-formulator-api"}

# Log application startup
logger.info(f"Starting {settings.API_TITLE} v{settings.API_VERSION}")
logger.info(f"Environment: {settings.ENVIRONMENT}")
logger.info(f"Debug mode: {settings.DEBUG}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

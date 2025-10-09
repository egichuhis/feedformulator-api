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
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None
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

# Add root endpoint for backward compatibility
@app.get("/")
async def root():
    """Root endpoint - health check"""
    return {"message": "Feed Formulator API is running", "status": "healthy"}

@app.get("/health")
async def health_check():
    """Health check endpoint for Render"""
    return {"status": "healthy", "service": "feed-formulator-api"}

# Add legacy endpoints for backward compatibility
@app.post("/optimize")
async def optimize_feed_legacy(*args, **kwargs):
    """Legacy optimize endpoint - redirects to new API"""
    from app.api.optimization import optimize_feed
    return await optimize_feed(*args, **kwargs)

@app.post("/debug-sheets")
async def debug_sheets_legacy(*args, **kwargs):
    """Legacy debug endpoint - redirects to new API"""
    from app.api.debug import debug_sheets
    return await debug_sheets(*args, **kwargs)

@app.post("/analyze-constraints")
async def analyze_constraints_legacy(*args, **kwargs):
    """Legacy analyze endpoint - redirects to new API"""
    from app.api.debug import analyze_constraints
    return await analyze_constraints(*args, **kwargs)

@app.post("/optimize-relaxed")
async def optimize_feed_relaxed_legacy(*args, **kwargs):
    """Legacy relaxed optimize endpoint - redirects to new API"""
    from app.api.optimization import optimize_feed_relaxed
    return await optimize_feed_relaxed(*args, **kwargs)

# Log application startup
logger.info(f"Starting {settings.API_TITLE} v{settings.API_VERSION}")
logger.info(f"Environment: {settings.ENVIRONMENT}")
logger.info(f"Debug mode: {settings.DEBUG}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

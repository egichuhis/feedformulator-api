"""
API package initialization.
"""
from fastapi import APIRouter
from app.api import health, optimization, debug, strategies

# Create main API router
api_router = APIRouter()

# Include all sub-routers
api_router.include_router(health.router)
api_router.include_router(optimization.router)
api_router.include_router(debug.router)
api_router.include_router(strategies.router)

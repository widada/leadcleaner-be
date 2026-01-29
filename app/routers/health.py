"""
LeadCleaner AI - Health Router
Health check endpoint.
"""

from fastapi import APIRouter

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok"}


@router.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "LeadCleaner AI",
        "version": "1.0.0",
        "status": "running",
    }

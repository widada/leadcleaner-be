"""
LeadCleaner AI - FastAPI Application
Main application entry point.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.exceptions import LeadCleanerError, AuthError
from app.routers import health, users, jobs, results, exports
from db.mongo import mongo_client, create_indexes


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    mongo_client.connect()
    await create_indexes()
    yield
    # Shutdown
    mongo_client.close()


app = FastAPI(
    title=settings.app_name,
    description="Backend for LeadCleaner AI - CSV lead processing pipeline",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.is_development else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Exception handlers
@app.exception_handler(LeadCleanerError)
async def leadcleaner_error_handler(request: Request, exc: LeadCleanerError):
    """Handle LeadCleaner custom exceptions."""
    status_code = 400
    if isinstance(exc, AuthError):
        status_code = 401
        if "Insufficient credits" in exc.message:
            status_code = 402

    return JSONResponse(
        status_code=status_code,
        content={"error": exc.to_dict()},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions."""
    if settings.debug:
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": str(exc),
                    "detail": None,
                }
            },
        )

    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "detail": None,
            }
        },
    )


# Include routers
app.include_router(health.router)


# API prefix router (for /api/*)
api_router = FastAPI(
    title=f"{settings.app_name} API",
    version="1.0.0",
)

# Include API routers
api_router.include_router(users.router)
api_router.include_router(jobs.router)
api_router.include_router(results.router)
api_router.include_router(exports.router)


# Mount API router
app.mount("/api", api_router)

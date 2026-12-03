"""
OWL's Nest Backend — FastAPI application entry point.
Milestone 0: health check only. No product, nutrition, or scoring logic yet.
"""

from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.api.v1.router import router as v1_router
from app.config import settings


class HealthResponse(BaseModel):
    """Authoritative Milestone 0 health endpoint contract."""

    status: Literal["ok"]
    service: Literal["owls-nest-backend"]
    version: str


app = FastAPI(
    title="OWL's Nest API",
    description="Nutrition intelligence backend — global packaged food scanner.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# ---------------------------------------------------------------------------
# CORS — during local development allow the Next.js dev server.
# In production this will be restricted to the deployed frontend domain.
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
app.include_router(v1_router, prefix="/api/v1")


@app.get("/health", tags=["health"], response_model=HealthResponse)
async def health() -> HealthResponse:
    """
    Liveness check. Returns service status, identifier, and version.
    Used by M0 local connectivity verification.
    """
    return HealthResponse(
        status="ok",
        service="owls-nest-backend",
        version=app.version,
    )

"""
OWL's Nest Backend — FastAPI application entry point.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.api.v1.router import router as v1_router
from app.config import settings
from app.db.session import async_session_factory, engine
from app.integrations.open_food_facts.client import OFFClient, SlidingWindowRateLimiter
from app.services.product_lookup import KeyedLockRegistry, ProductLookupService


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize app-scoped OFF client, limiter, lock registry, and lookup service."""
    rate_limiter = SlidingWindowRateLimiter(
        max_requests=settings.off_read_rate_limit_per_minute,
        window_seconds=60.0,
    )
    off_client = OFFClient(rate_limiter=rate_limiter)
    lock_registry = KeyedLockRegistry(max_entries=settings.lookup_lock_max_entries)
    product_lookup_service = ProductLookupService(
        session_factory=async_session_factory,
        off_client=off_client,
        lock_registry=lock_registry,
    )
    app.state.rate_limiter = rate_limiter
    app.state.off_client = off_client
    app.state.lock_registry = lock_registry
    app.state.product_lookup_service = product_lookup_service
    try:
        yield
    finally:
        cleanup_errors: list[Exception] = []
        try:
            await off_client.aclose()
        except Exception as exc:
            cleanup_errors.append(exc)
        finally:
            try:
                await engine.dispose()
            except Exception as exc:
                cleanup_errors.append(exc)
        for attr in (
            "product_lookup_service",
            "lock_registry",
            "off_client",
            "rate_limiter",
        ):
            if hasattr(app.state, attr):
                delattr(app.state, attr)
        if len(cleanup_errors) == 1:
            raise cleanup_errors[0]
        if len(cleanup_errors) > 1:
            raise ExceptionGroup("Lifespan shutdown cleanup errors", cleanup_errors)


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
    lifespan=lifespan,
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

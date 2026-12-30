"""
OWL's Nest Backend — FastAPI application entry point.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import router as v1_router
from app.config import settings
from app.db.session import async_session_factory, engine
from app.integrations.open_food_facts.client import OFFClient, SlidingWindowRateLimiter
from app.schemas.errors import ErrorDetail, ErrorResponse
from app.services.http_rate_limit import (
    HttpRateLimitExceededError,
    PerIpSlidingWindowLimiter,
    enforce_http_rate_limit,
)
from app.services.observability import emit_operational_event
from app.services.product_lookup import KeyedLockRegistry, ProductLookupService
from app.services.scoring.ai_client import GeminiAIFallbackClient, PostgresAIBudgetGuard

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize app-scoped OFF client, limiters, lock registry, and lookup service."""
    rate_limiter = SlidingWindowRateLimiter(
        max_requests=settings.off_read_rate_limit_per_minute,
        window_seconds=60.0,
    )
    http_rate_limiter = PerIpSlidingWindowLimiter(
        max_requests=settings.http_rate_limit_per_minute,
        window_seconds=60.0,
        max_clients=settings.http_rate_limit_max_clients,
    )
    off_client = OFFClient(rate_limiter=rate_limiter)
    ai_budget_guard: PostgresAIBudgetGuard | None = None
    ai_client: GeminiAIFallbackClient | None = None
    if settings.ai_scoring_enabled:
        provider = settings.ai_scoring_provider.strip().lower()
        if provider != "gemini":
            raise ValueError(f"Unsupported AI scoring provider: {settings.ai_scoring_provider!r}")
        raw_api_key = settings.ai_scoring_api_key
        api_key = raw_api_key.get_secret_value().strip() if raw_api_key is not None else ""
        if not api_key:
            raise ValueError("ai_scoring_api_key is required when ai_scoring_enabled=True.")
        ai_budget_guard = PostgresAIBudgetGuard(
            session_factory=async_session_factory,
            provider=provider,
            max_per_minute=settings.ai_scoring_max_requests_per_minute,
            max_per_day=settings.ai_scoring_daily_max_calls,
        )
        ai_client = GeminiAIFallbackClient(
            api_key=api_key,
            model_id=settings.ai_scoring_model_id,
            base_url=settings.ai_scoring_base_url,
            timeout_seconds=settings.ai_scoring_timeout_seconds,
            max_requests_per_minute=settings.ai_scoring_max_requests_per_minute,
            daily_max_calls=settings.ai_scoring_daily_max_calls,
            budget_guard=ai_budget_guard,
        )
    lock_registry = KeyedLockRegistry(max_entries=settings.lookup_lock_max_entries)
    product_lookup_service = ProductLookupService(
        session_factory=async_session_factory,
        off_client=off_client,
        lock_registry=lock_registry,
        v36_scoring_engine_version=settings.scoring_v36_engine_version,
        ai_client=ai_client,
        ai_scoring_enabled=settings.ai_scoring_enabled,
    )
    app.state.rate_limiter = rate_limiter
    app.state.http_rate_limiter = http_rate_limiter
    app.state.off_client = off_client
    app.state.ai_budget_guard = ai_budget_guard
    app.state.ai_client = ai_client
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
        if ai_client is not None:
            try:
                await ai_client.aclose()
            except Exception as exc:
                cleanup_errors.append(exc)
        try:
            await engine.dispose()
        except Exception as exc:
            cleanup_errors.append(exc)
        for attr in (
            "product_lookup_service",
            "lock_registry",
            "ai_client",
            "ai_budget_guard",
            "off_client",
            "http_rate_limiter",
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


class ReadinessResponse(BaseModel):
    """Database-backed readiness endpoint contract."""

    status: Literal["ready", "unavailable"]
    service: Literal["owls-nest-backend"]
    version: str
    database: Literal["reachable", "unreachable"]


def create_app(*, app_env: str | None = None) -> FastAPI:
    """Create and configure the OWL's Nest FastAPI application instance."""
    resolved_env = (app_env if app_env is not None else settings.app_env).strip().lower()
    is_production = resolved_env == "production"

    application = FastAPI(
        title="OWL's Nest API",
        description="Nutrition intelligence backend — global packaged food scanner.",
        version="0.1.0",
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def _attach_security_headers(request: Request, call_next: object) -> object:
        response = await call_next(request)  # type: ignore[operator]
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        if request.url.path in {"/health", "/health/ready"} or response.status_code >= 400:
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    # ---------------------------------------------------------------------------
    # CORS — during local development allow the Next.js dev server.
    # In production this will be restricted to the deployed frontend domain.
    # ---------------------------------------------------------------------------
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["Content-Type"],
    )

    @application.exception_handler(StarletteHTTPException)
    async def _handle_http_exception(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        status_code = exc.status_code
        if status_code == 404:
            code = "NOT_FOUND"
            message = "The requested endpoint was not found."
        elif status_code == 405:
            code = "METHOD_NOT_ALLOWED"
            message = "HTTP method not allowed for this endpoint."
        else:
            code = f"HTTP_{status_code}"
            message = "Request could not be completed."
        payload = ErrorResponse(
            error=ErrorDetail(
                code=code,
                message=message,
                details=None,
            )
        )
        return JSONResponse(status_code=status_code, content=payload.model_dump(mode="json"))

    @application.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        _request: Request,
        _exc: RequestValidationError,
    ) -> JSONResponse:
        payload = ErrorResponse(
            error=ErrorDetail(
                code="VALIDATION_ERROR",
                message="Invalid request parameters.",
                details=None,
            )
        )
        return JSONResponse(status_code=422, content=payload.model_dump(mode="json"))

    @application.exception_handler(HttpRateLimitExceededError)
    async def _handle_http_rate_limit(
        request: Request,
        exc: HttpRateLimitExceededError,
    ) -> JSONResponse:
        emit_operational_event(
            logger,
            event="http_rate_limited",
            level=logging.WARNING,
            path=request.url.path,
            retry_after_seconds=exc.retry_after_seconds,
        )
        payload = ErrorResponse(
            error=ErrorDetail(
                code="HTTP_RATE_LIMITED",
                message="Too many product lookup requests. Please retry later.",
                details={"retry_after_seconds": exc.retry_after_seconds},
            )
        )
        return JSONResponse(
            status_code=429,
            content=payload.model_dump(mode="json"),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )

    application.include_router(
        v1_router,
        prefix="/api/v1",
        dependencies=[Depends(enforce_http_rate_limit)],
    )

    @application.get("/health", tags=["health"], response_model=HealthResponse)
    async def health() -> HealthResponse:
        """
        Liveness check. Returns service status, identifier, and version.
        Used by M0 local connectivity verification.
        """
        return HealthResponse(
            status="ok",
            service="owls-nest-backend",
            version=application.version,
        )

    @application.get(
        "/health/ready",
        tags=["health"],
        response_model=ReadinessResponse,
        responses={
            503: {
                "model": ReadinessResponse,
                "description": "Database connectivity unavailable",
            },
        },
    )
    async def health_ready() -> ReadinessResponse | JSONResponse:
        """
        Readiness check. Verifies live PostgreSQL connectivity via ``SELECT 1``
        without exposing credentials or driver error internals.
        """
        try:
            async with async_session_factory() as session:
                await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=3.0)
        except Exception as exc:
            emit_operational_event(
                logger,
                event="health_readiness_failed",
                level=logging.WARNING,
                error_type=type(exc).__name__,
            )
            payload = ReadinessResponse(
                status="unavailable",
                service="owls-nest-backend",
                version=application.version,
                database="unreachable",
            )
            return JSONResponse(status_code=503, content=payload.model_dump(mode="json"))

        return ReadinessResponse(
            status="ready",
            service="owls-nest-backend",
            version=application.version,
            database="reachable",
        )

    return application


app = create_app()

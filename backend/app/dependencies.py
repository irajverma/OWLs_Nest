"""Shared FastAPI dependencies for database sessions and app-scoped lookup services."""

from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import async_session_factory
from app.integrations.open_food_facts.client import OFFClient
from app.services.product_lookup import ProductLookupService


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session and ensure it is closed after the request."""
    async with async_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()


def get_off_client(request: Request) -> OFFClient:
    """Return the app-scoped Open Food Facts client initialized during lifespan."""
    client = getattr(request.app.state, "off_client", None)
    if client is None:
        raise RuntimeError(
            "Application lifespan has not initialized OFFClient; refusing unclosed per-request fallback."
        )
    return client


def get_product_lookup_service(request: Request) -> ProductLookupService:
    """Return the app-scoped ProductLookupService initialized during lifespan."""
    service = getattr(request.app.state, "product_lookup_service", None)
    if service is None:
        raise RuntimeError(
            "Application lifespan has not initialized ProductLookupService; "
            "refusing unclosed per-request fallback."
        )
    return service

"""
Milestone 0 tests — health endpoint and configuration.
These run without a database connection (the health endpoint is DB-independent).
"""

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def test_health_returns_200(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200


async def test_health_response_exact_schema(client: AsyncClient) -> None:
    response = await client.get("/health")
    body = response.json()
    assert body == {
        "status": "ok",
        "service": "owls-nest-backend",
        "version": "0.1.0",
    }


async def test_health_content_type(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert "application/json" in response.headers["content-type"]


async def test_docs_available(client: AsyncClient) -> None:
    """OpenAPI docs should be accessible (FastAPI auto-generated)."""
    response = await client.get("/docs")
    assert response.status_code == 200


async def test_openapi_schema(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "OWL's Nest API"
    assert "/health" in schema["paths"]
    health_schema = schema["components"]["schemas"]["HealthResponse"]
    assert set(health_schema["required"]) == {"status", "service", "version"}

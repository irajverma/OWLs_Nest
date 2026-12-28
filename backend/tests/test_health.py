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
    assert "/health/ready" in schema["paths"]
    health_schema = schema["components"]["schemas"]["HealthResponse"]
    assert set(health_schema["required"]) == {"status", "service", "version"}
    ready_schema = schema["components"]["schemas"]["ReadinessResponse"]
    assert set(ready_schema["required"]) == {"status", "service", "version", "database"}


async def test_health_ready_returns_200_with_reachable_db(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.main as main_module

    class _HealthySession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc: object) -> None:
            return None

        async def execute(self, stmt: object) -> int:
            assert "SELECT 1" in str(stmt)
            return 1

    monkeypatch.setattr(main_module, "async_session_factory", lambda: _HealthySession())
    response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "owls-nest-backend",
        "version": "0.1.0",
        "database": "reachable",
    }


async def test_health_ready_live_postgresql_integration(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify real PostgreSQL 16 SELECT 1 readiness check when database is reachable."""
    from sqlalchemy import pool
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

    import app.main as main_module
    from app.config import settings

    test_engine = create_async_engine(settings.database_url, poolclass=pool.NullPool)
    factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    monkeypatch.setattr(main_module, "async_session_factory", factory)
    try:
        response = await client.get("/health/ready")
    finally:
        await test_engine.dispose()

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "owls-nest-backend",
        "version": "0.1.0",
        "database": "reachable",
    }


async def test_health_ready_returns_503_on_unreachable_db_without_secret_leak(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    import app.main as main_module

    class _FailingSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc: object) -> None:
            return None

        async def execute(self, _stmt: object) -> None:
            raise OSError(
                "Connection failed to postgresql+asyncpg://u:TOP_SECRET_PW@db.example:5432/prod"
            )

    monkeypatch.setattr(main_module, "async_session_factory", lambda: _FailingSession())
    with caplog.at_level("WARNING"):
        ready_resp = await client.get("/health/ready")
        live_resp = await client.get("/health")

    assert live_resp.status_code == 200
    assert ready_resp.status_code == 503
    assert ready_resp.json() == {
        "status": "unavailable",
        "service": "owls-nest-backend",
        "version": "0.1.0",
        "database": "unreachable",
    }
    assert "TOP_SECRET_PW" not in ready_resp.text
    assert "TOP_SECRET_PW" not in caplog.text


async def test_health_ready_returns_503_on_timeout(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.main as main_module

    class _HangingSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc: object) -> None:
            return None

        async def execute(self, _stmt: object) -> None:
            raise TimeoutError("DB query timed out")

    monkeypatch.setattr(main_module, "async_session_factory", lambda: _HangingSession())
    response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["database"] == "unreachable"


async def test_baseline_security_headers_present_and_docs_disabled_in_production(
    client: AsyncClient,
) -> None:
    from app.main import create_app

    dev_resp = await client.get("/health")
    assert dev_resp.headers["x-content-type-options"] == "nosniff"
    assert dev_resp.headers["x-frame-options"] == "DENY"
    assert dev_resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert dev_resp.headers["x-permitted-cross-domain-policies"] == "none"
    assert dev_resp.headers["cache-control"] == "no-store"
    assert "camera=()" in dev_resp.headers["permissions-policy"]

    prod_app = create_app(app_env="production")
    async with AsyncClient(
        transport=ASGITransport(app=prod_app),
        base_url="http://prodtest",
    ) as prod_client:
        health_resp = await prod_client.get("/health")
        assert health_resp.status_code == 200
        assert health_resp.headers["x-content-type-options"] == "nosniff"
        assert health_resp.headers["x-frame-options"] == "DENY"
        assert health_resp.headers["x-permitted-cross-domain-policies"] == "none"
        assert health_resp.headers["cache-control"] == "no-store"

        for doc_path in ("/docs", "/redoc", "/openapi.json"):
            doc_resp = await prod_client.get(doc_path)
            assert doc_resp.status_code == 404, f"{doc_path} must be disabled in production"
            assert doc_resp.headers["cache-control"] == "no-store"
            assert doc_resp.json()["error"]["code"] == "NOT_FOUND"

        method_resp = await prod_client.post("/health")
        assert method_resp.status_code == 405
        assert method_resp.headers["cache-control"] == "no-store"
        assert method_resp.json()["error"]["code"] == "METHOD_NOT_ALLOWED"

        cors_post = await prod_client.options(
            "/api/v1/products/3017620422003",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert cors_post.status_code == 400
        assert "POST" not in cors_post.headers.get("access-control-allow-methods", "")

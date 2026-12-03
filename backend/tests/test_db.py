"""
Database configuration and connectivity tests.
Verifies engine configuration and provides connection verification.
"""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.config import settings
from app.db.session import engine


def test_engine_configured() -> None:
    """Verify that SQLAlchemy async engine is properly configured."""
    assert engine is not None
    assert "asyncpg" in str(engine.url)
    assert engine.url.database == "owls_nest" or "test" in str(engine.url)


async def test_database_connection() -> None:
    """
    Attempt to connect to the configured PostgreSQL database.
    If PostgreSQL is running (via Docker Compose or local server), verifies SELECT 1.
    If the database server is not currently reachable, logs the operational status.
    """
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            assert result.scalar() == 1
    except (OperationalError, OSError) as exc:
        pytest.skip(
            f"PostgreSQL server not reachable at {settings.database_url} "
            f"(start with 'docker compose up -d db'): {exc}"
        )

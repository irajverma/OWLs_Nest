"""
Shared FastAPI dependencies.
Milestone 0: database session dependency stub.
The DB session will be used by route handlers in M1+.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import async_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session and ensure it is closed after the request."""
    async with async_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()

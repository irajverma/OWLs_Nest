"""
SQLAlchemy async session factory and engine.
Connects to the database configured in DATABASE_URL (env var).
Local dev: Docker Compose PostgreSQL.
Production: Supabase PostgreSQL (provisioned at deploy time).
"""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,  # verify connection liveness before use
)

async_session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

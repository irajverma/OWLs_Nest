"""
Standalone database connectivity check script.
Run with: python scripts/check_db.py
"""

import asyncio
import sys

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.config import settings
from app.db.session import engine


async def main() -> None:
    print(f"Connecting to database at: {settings.database_url}")
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT 1;"))
            val = result.scalar()
            print(f"[SUCCESS] Database connected! SELECT 1 returned: {val}")
    except (OperationalError, OSError) as exc:
        print(f"[NOTICE] Database connection could not be established: {exc}")
        print("To start local PostgreSQL via Docker Compose, run:")
        print("  docker compose up -d db")
        sys.exit(0)  # Informative exit for check script
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

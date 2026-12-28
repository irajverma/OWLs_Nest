FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install uv for fast dependency installation
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Copy dependency manifest first (layer caching)
COPY pyproject.toml README.md ./

# Install runtime dependencies only (never dev tools)
RUN uv pip install --system --no-cache -r pyproject.toml

# Copy application source and Alembic migration files
COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini .

# Install the application package cleanly without dev extras
RUN uv pip install --system --no-cache --no-deps .

# Create and switch to a non-root runtime user
RUN groupadd --system appuser \
    && useradd --system --gid appuser --home-dir /app --no-create-home appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3); sys.exit(0 if r.status == 200 else 1)"]

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

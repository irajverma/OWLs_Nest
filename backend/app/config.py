"""
Application configuration — loaded from environment variables.
Uses Pydantic Settings v2 for type-safe env var parsing.

Local dev: values come from backend/.env (created from .env.example).
Production: values come from the hosting provider's environment.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------
    app_env: str = "development"
    debug: bool = False

    # ------------------------------------------------------------------
    # Database
    # Local dev:   postgresql+asyncpg://owl:owl@localhost:5432/owls_nest
    # Production:  postgresql+asyncpg://<user>:<pass>@<host>:<port>/<db>
    #              (Supabase direct connection string — no Supabase SDK)
    # ------------------------------------------------------------------
    database_url: str = "postgresql+asyncpg://owl:owl@localhost:5432/owls_nest"

    # ------------------------------------------------------------------
    # CORS — space-separated list of allowed frontend origins.
    # Local:      http://localhost:3000
    # Production: https://your-deployed-domain.com  (set at deploy time)
    # ------------------------------------------------------------------
    cors_origins_raw: str = "http://localhost:3000"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]


settings = Settings()

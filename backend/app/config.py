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

    # ------------------------------------------------------------------
    # Open Food Facts API v3 Integration (M1-B)
    # ------------------------------------------------------------------
    off_base_url: str = "https://world.openfoodfacts.org"
    off_user_agent: str = "OWLsNest/0.1.0 (https://github.com/irajverma/OWLs_Nest)"
    off_connect_timeout_seconds: float = 3.0
    off_read_timeout_seconds: float = 8.0
    off_request_deadline_seconds: float = 10.0
    off_max_response_bytes: int = 2 * 1024 * 1024
    off_read_rate_limit_per_minute: int = 15
    off_max_redirect_hops: int = 2
    off_max_retries: int = 1
    off_retry_jitter_max_seconds: float = 0.5
    off_allow_staging: bool = False
    off_v36_enabled: bool = False

    # ------------------------------------------------------------------
    # Cache, Concurrency & Refresh Lease Orchestration (M1-D)
    # ------------------------------------------------------------------
    product_cache_ttl_days: int = 30
    refresh_lease_seconds: int = 45
    refresh_failure_cooldown_minutes: int = 15
    lookup_lock_max_entries: int = 1024

    # ------------------------------------------------------------------
    # Scoring Engine Persistence (M3 Stage 3B — default disabled)
    # ------------------------------------------------------------------
    scoring_compute_enabled: bool = False
    # Stage 4 public API scoring projection (default disabled; fails closed if compute=False)
    scoring_public_exposure_enabled: bool = False

    @property
    def effective_scoring_public_exposure(self) -> bool:
        """Fail closed: never expose scoring publicly when scoring computation is disabled."""
        return bool(self.scoring_public_exposure_enabled and self.scoring_compute_enabled)


settings = Settings()

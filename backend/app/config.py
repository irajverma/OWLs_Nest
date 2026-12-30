"""
Application configuration — loaded from environment variables.
Uses Pydantic Settings v2 for type-safe env var parsing.

Local dev: values come from backend/.env (created from .env.example).
Production: values come from the hosting provider's environment.
"""

import ipaddress
from typing import Literal, Self
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr, model_validator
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
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout_seconds: float = 10.0
    db_pool_recycle_seconds: int = 1800

    # ------------------------------------------------------------------
    # CORS — comma-separated list of allowed frontend origins.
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
    off_v36_enabled: bool = True

    # ------------------------------------------------------------------
    # Cache, Concurrency & Refresh Lease Orchestration (M1-D)
    # ------------------------------------------------------------------
    product_cache_ttl_days: int = 30
    refresh_lease_seconds: int = 45
    refresh_failure_cooldown_minutes: int = 15
    lookup_lock_max_entries: int = 1024

    # ------------------------------------------------------------------
    # Scoring Engine Persistence & Public Launch Defaults
    # ------------------------------------------------------------------
    scoring_compute_enabled: bool = True
    # Stage 4 public API scoring projection (fails closed if compute=False)
    scoring_public_exposure_enabled: bool = True
    scoring_v36_engine_version: Literal["v1.1.0", "v2.0.0", "v3.0.0"] = "v2.0.0"

    # ------------------------------------------------------------------
    # AI-Assisted Scoring Fallback (Phase A — disabled by default)
    # ------------------------------------------------------------------
    ai_scoring_enabled: bool = False
    ai_scoring_provider: Literal["gemini"] = "gemini"
    ai_scoring_model_id: str = "gemini-3.5-flash-lite"
    ai_scoring_api_key: SecretStr | None = None
    ai_scoring_base_url: str = "https://generativelanguage.googleapis.com"
    ai_scoring_timeout_seconds: float = 3.5
    ai_scoring_max_requests_per_minute: int = 30
    ai_scoring_daily_max_calls: int = 1000

    # ------------------------------------------------------------------
    # M4 Stage A HTTP Ingress Rate Limiting & Reverse-Proxy Trust
    # ------------------------------------------------------------------
    http_rate_limit_enabled: bool = True
    http_rate_limit_per_minute: int = 60
    http_rate_limit_max_clients: int = 10_000
    # Comma-separated trusted proxy CIDRs (empty => ignore X-Forwarded-For completely)
    trusted_proxy_cidrs_raw: str = ""

    @property
    def trusted_proxy_networks(
        self,
    ) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
        networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        for raw in self.trusted_proxy_cidrs_raw.split(","):
            cleaned = raw.strip()
            if cleaned:
                networks.append(ipaddress.ip_network(cleaned, strict=False))
        return tuple(networks)

    @model_validator(mode="after")
    def _validate_runtime_security_settings(self) -> Self:
        if self.db_pool_size < 1:
            raise ValueError("db_pool_size must be >= 1.")
        if self.db_max_overflow < 0:
            raise ValueError("db_max_overflow must be >= 0.")
        if self.db_pool_timeout_seconds <= 0:
            raise ValueError("db_pool_timeout_seconds must be > 0.")
        if self.db_pool_recycle_seconds < -1 or self.db_pool_recycle_seconds == 0:
            raise ValueError("db_pool_recycle_seconds must be -1 or >= 1.")
        if self.http_rate_limit_per_minute < 1:
            raise ValueError("http_rate_limit_per_minute must be >= 1.")
        if self.http_rate_limit_max_clients < 1:
            raise ValueError("http_rate_limit_max_clients must be >= 1.")
        if self.ai_scoring_timeout_seconds <= 0 or self.ai_scoring_timeout_seconds > 30:
            raise ValueError("ai_scoring_timeout_seconds must be in (0, 30].")
        if self.ai_scoring_max_requests_per_minute < 1:
            raise ValueError("ai_scoring_max_requests_per_minute must be >= 1.")
        if self.ai_scoring_daily_max_calls < 1:
            raise ValueError("ai_scoring_daily_max_calls must be >= 1.")
        parsed_ai_url = urlsplit(self.ai_scoring_base_url)
        if (
            parsed_ai_url.scheme.lower() != "https"
            or parsed_ai_url.hostname is None
            or parsed_ai_url.hostname.lower() != "generativelanguage.googleapis.com"
            or parsed_ai_url.username is not None
            or parsed_ai_url.password is not None
            or parsed_ai_url.port not in (None, 443)
            or parsed_ai_url.path not in ("", "/")
            or parsed_ai_url.query
            or parsed_ai_url.fragment
        ):
            raise ValueError(
                "ai_scoring_base_url must be https://generativelanguage.googleapis.com."
            )
        if self.ai_scoring_enabled and (
            self.ai_scoring_api_key is None
            or not self.ai_scoring_api_key.get_secret_value().strip()
        ):
            raise ValueError("ai_scoring_api_key is required when ai_scoring_enabled=True.")
        # Validate CIDR formatting upfront even outside production
        _ = self.trusted_proxy_networks

        parsed_db_url = urlsplit(self.database_url)
        query_params = {k.lower(): v for k, v in parse_qs(parsed_db_url.query).items()}
        if "sslmode" in query_params:
            raise ValueError(
                "DATABASE_URL uses 'sslmode=', which asyncpg rejects; "
                "use '?ssl=require' or '?ssl=verify-full' instead."
            )

        if self.app_env.strip().lower() == "production":
            if self.debug:
                raise ValueError("Production configuration forbids DEBUG=true.")
            if parsed_db_url.scheme.lower() != "postgresql+asyncpg":
                raise ValueError(
                    "Production DATABASE_URL must use the 'postgresql+asyncpg' driver scheme."
                )
            origins = self.cors_origins
            if not origins:
                raise ValueError(
                    "Production CORS configuration requires at least one explicit HTTPS origin."
                )
            for origin in origins:
                if origin == "*" or "*" in origin or origin.lower() == "null":
                    raise ValueError(f"Production CORS forbids wildcard or null origin: {origin!r}")
                if not origin.lower().startswith("https://"):
                    raise ValueError(f"Production CORS requires https:// origins, got {origin!r}")
        return self

    @property
    def effective_scoring_public_exposure(self) -> bool:
        """Fail closed: never expose scoring publicly when scoring computation is disabled."""
        return bool(self.scoring_public_exposure_enabled and self.scoring_compute_enabled)


settings = Settings()

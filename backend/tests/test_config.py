"""
Configuration unit tests — verify Settings loads correctly.
"""

import pytest

from app.config import Settings


def _isolated_settings(monkeypatch: pytest.MonkeyPatch, **overrides: object) -> Settings:
    """Instantiate Settings isolated from process env vars and any local .env file."""
    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)
    return Settings(_env_file=None, **overrides)


def test_default_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(monkeypatch)
    assert s.app_env == "development"


def test_cors_origins_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(
        monkeypatch,
        cors_origins_raw="http://localhost:3000,http://localhost:3001",
    )
    assert "http://localhost:3000" in s.cors_origins
    assert "http://localhost:3001" in s.cors_origins


def test_cors_origins_single(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(monkeypatch, cors_origins_raw="http://localhost:3000")
    assert s.cors_origins == ["http://localhost:3000"]


def test_database_url_has_asyncpg_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(monkeypatch)
    assert "asyncpg" in s.database_url


def test_debug_default_false(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(monkeypatch)
    assert s.debug is False


def test_off_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(monkeypatch)
    assert s.off_base_url == "https://world.openfoodfacts.org"
    assert s.off_connect_timeout_seconds == 3.0
    assert s.off_read_timeout_seconds == 8.0
    assert s.off_request_deadline_seconds == 10.0
    assert s.off_max_response_bytes == 2 * 1024 * 1024
    assert s.off_read_rate_limit_per_minute == 15
    assert s.off_max_redirect_hops == 2
    assert s.off_max_retries == 1
    assert s.off_allow_staging is False
    assert s.off_v36_enabled is True


def test_lookup_cache_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(monkeypatch)
    assert s.product_cache_ttl_days == 30
    assert s.refresh_lease_seconds == 45
    assert s.refresh_failure_cooldown_minutes == 15
    assert s.lookup_lock_max_entries == 1024
    assert s.scoring_compute_enabled is True
    assert s.scoring_public_exposure_enabled is True
    assert s.scoring_v36_engine_version == "v2.0.0"
    assert s.effective_scoring_public_exposure is True


def test_scoring_public_exposure_fails_closed_when_compute_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s_disabled = _isolated_settings(
        monkeypatch,
        scoring_compute_enabled=False,
        scoring_public_exposure_enabled=True,
    )
    assert s_disabled.scoring_compute_enabled is False
    assert s_disabled.scoring_public_exposure_enabled is True
    assert s_disabled.effective_scoring_public_exposure is False

    s_enabled = _isolated_settings(
        monkeypatch,
        scoring_compute_enabled=True,
        scoring_public_exposure_enabled=True,
    )
    assert s_enabled.effective_scoring_public_exposure is True


def test_http_rate_limit_and_proxy_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(monkeypatch)
    assert s.http_rate_limit_enabled is True
    assert s.http_rate_limit_per_minute == 60
    assert s.http_rate_limit_max_clients == 10_000
    assert s.trusted_proxy_networks == ()


def test_trusted_proxy_cidrs_and_rate_limit_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = _isolated_settings(
        monkeypatch,
        trusted_proxy_cidrs_raw="10.0.0.0/8, 172.16.0.0/12",
        http_rate_limit_per_minute=120,
        http_rate_limit_max_clients=500,
    )
    assert [str(net) for net in s.trusted_proxy_networks] == ["10.0.0.0/8", "172.16.0.0/12"]

    with pytest.raises(ValueError, match="http_rate_limit_per_minute"):
        _isolated_settings(monkeypatch, http_rate_limit_per_minute=0)

    with pytest.raises(ValueError, match="http_rate_limit_max_clients"):
        _isolated_settings(monkeypatch, http_rate_limit_max_clients=0)

    with pytest.raises(ValueError):
        _isolated_settings(monkeypatch, trusted_proxy_cidrs_raw="not-a-cidr")


def test_production_cors_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    s_ok = _isolated_settings(
        monkeypatch,
        app_env="production",
        cors_origins_raw="https://app.owlsnest.example,https://www.owlsnest.example",
    )
    assert s_ok.cors_origins == [
        "https://app.owlsnest.example",
        "https://www.owlsnest.example",
    ]

    for bad_cors in (
        "",
        "*",
        "null",
        "http://app.owlsnest.example",
        "https://*.owlsnest.example",
        "https://ok.example,http://insecure.example",
    ):
        with pytest.raises(ValueError, match="Production CORS"):
            _isolated_settings(
                monkeypatch,
                app_env="production",
                cors_origins_raw=bad_cors,
            )


def test_database_url_ssl_and_production_scheme_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject unsupported asyncpg sslmode= parameter and accept ?ssl=require."""
    from sqlalchemy.engine import make_url
    from sqlalchemy.ext.asyncio import create_async_engine

    with pytest.raises(ValueError, match="sslmode="):
        _isolated_settings(
            monkeypatch,
            database_url="postgresql+asyncpg://u:p@db.example.com:5432/owls_nest?sslmode=require",
        )

    with pytest.raises(ValueError, match="postgresql\\+asyncpg"):
        _isolated_settings(
            monkeypatch,
            app_env="production",
            cors_origins_raw="https://app.owlsnest.example",
            database_url="postgresql://u:p@db.example.com:5432/owls_nest?ssl=require",
        )

    s_ssl = _isolated_settings(
        monkeypatch,
        app_env="production",
        cors_origins_raw="https://app.owlsnest.example",
        database_url="postgresql+asyncpg://u:p@db.example.com:5432/owls_nest?ssl=require",
        trusted_proxy_cidrs_raw="10.0.0.0/8",
    )
    engine = create_async_engine(s_ssl.database_url)
    _, connect_kwargs = engine.dialect.create_connect_args(make_url(s_ssl.database_url))
    assert connect_kwargs["ssl"] == "require"


def test_env_examples_and_dockerfile_deployment_hygiene(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify .env.example templates, Dockerfile non-root/healthcheck/prod deps, and .dockerignore."""
    import pathlib

    repo_root = pathlib.Path(__file__).resolve().parents[2]
    backend_env = (repo_root / "backend" / ".env.example").read_text(encoding="utf-8")
    frontend_env = (repo_root / "frontend" / ".env.example").read_text(encoding="utf-8")
    dockerfile = (repo_root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    dockerignore = (repo_root / "backend" / ".dockerignore").read_text(encoding="utf-8")

    # Parse non-comment key=value lines from backend/.env.example and verify Settings compatibility
    parsed_env: dict[str, str] = {}
    for raw_line in backend_env.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        parsed_env[k.strip()] = v.strip()

    for required_key in (
        "APP_ENV",
        "DEBUG",
        "DATABASE_URL",
        "CORS_ORIGINS_RAW",
        "HTTP_RATE_LIMIT_ENABLED",
        "HTTP_RATE_LIMIT_PER_MINUTE",
        "HTTP_RATE_LIMIT_MAX_CLIENTS",
        "TRUSTED_PROXY_CIDRS_RAW",
        "OFF_V36_ENABLED",
        "SCORING_COMPUTE_ENABLED",
        "SCORING_PUBLIC_EXPOSURE_ENABLED",
        "SCORING_V36_ENGINE_VERSION",
    ):
        assert required_key in parsed_env

    for field_name in Settings.model_fields:
        monkeypatch.delenv(field_name.upper(), raising=False)
    for k, v in parsed_env.items():
        monkeypatch.setenv(k, v)
    loaded = Settings(_env_file=None)
    assert loaded.off_v36_enabled is True
    assert loaded.scoring_compute_enabled is True
    assert loaded.scoring_public_exposure_enabled is True
    assert loaded.scoring_v36_engine_version == "v2.0.0"
    assert loaded.effective_scoring_public_exposure is True

    assert "NEXT_PUBLIC_API_URL=" in frontend_env
    assert "INTERNAL_API_URL=" in frontend_env

    assert '".[dev]"' not in dockerfile
    assert "uv pip install --system --no-cache -r pyproject.toml" in dockerfile
    assert "COPY pyproject.toml README.md ./" in dockerfile
    assert "USER appuser" in dockerfile
    assert "HEALTHCHECK " in dockerfile
    assert "127.0.0.1:8000/health" in dockerfile
    assert "${PORT:-8000}" in dockerfile
    assert ".venv/" in dockerignore
    assert ".env" in dockerignore


def test_production_forbids_debug_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="DEBUG=true"):
        _isolated_settings(
            monkeypatch,
            app_env="production",
            debug=True,
            cors_origins_raw="https://app.owlsnest.example",
        )


def test_ai_scoring_defaults_and_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    s_default = _isolated_settings(monkeypatch)
    assert s_default.ai_scoring_enabled is False
    assert s_default.ai_scoring_provider == "gemini"
    assert s_default.ai_scoring_model_id == "gemini-3.5-flash-lite"
    assert s_default.ai_scoring_base_url == "https://generativelanguage.googleapis.com"

    with pytest.raises(ValueError, match="ai_scoring_api_key"):
        _isolated_settings(monkeypatch, ai_scoring_enabled=True, ai_scoring_api_key=None)

    for bad_url in (
        "http://generativelanguage.googleapis.com",
        "https://evil.example.com",
        "https://169.254.169.254",
        "https://generativelanguage.googleapis.com:8443",
        "https://user:pass@generativelanguage.googleapis.com",
        "https://generativelanguage.googleapis.com/custom",
    ):
        with pytest.raises(ValueError, match="generativelanguage.googleapis.com"):
            _isolated_settings(
                monkeypatch,
                ai_scoring_enabled=True,
                ai_scoring_api_key="test-key",
                ai_scoring_base_url=bad_url,
            )

    s_ok = _isolated_settings(
        monkeypatch,
        ai_scoring_enabled=True,
        ai_scoring_api_key="test-key",
    )
    assert s_ok.ai_scoring_enabled is True
    assert s_ok.ai_scoring_api_key is not None
    assert s_ok.ai_scoring_api_key.get_secret_value() == "test-key"


def test_db_pool_defaults_and_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    s_default = _isolated_settings(monkeypatch)
    assert s_default.db_pool_size == 5
    assert s_default.db_max_overflow == 10
    assert s_default.db_pool_timeout_seconds == 10.0
    assert s_default.db_pool_recycle_seconds == 1800

    with pytest.raises(ValueError, match="db_pool_size"):
        _isolated_settings(monkeypatch, db_pool_size=0)
    with pytest.raises(ValueError, match="db_max_overflow"):
        _isolated_settings(monkeypatch, db_max_overflow=-1)
    with pytest.raises(ValueError, match="db_pool_timeout_seconds"):
        _isolated_settings(monkeypatch, db_pool_timeout_seconds=0)
    with pytest.raises(ValueError, match="db_pool_recycle_seconds"):
        _isolated_settings(monkeypatch, db_pool_recycle_seconds=-2)
    with pytest.raises(ValueError, match="db_pool_recycle_seconds"):
        _isolated_settings(monkeypatch, db_pool_recycle_seconds=0)

    s_disabled_recycle = _isolated_settings(monkeypatch, db_pool_recycle_seconds=-1)
    assert s_disabled_recycle.db_pool_recycle_seconds == -1

    s_positive_recycle = _isolated_settings(monkeypatch, db_pool_recycle_seconds=3600)
    assert s_positive_recycle.db_pool_recycle_seconds == 3600

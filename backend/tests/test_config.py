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
    assert s.off_v36_enabled is False


def test_lookup_cache_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    s = _isolated_settings(monkeypatch)
    assert s.product_cache_ttl_days == 30
    assert s.refresh_lease_seconds == 45
    assert s.refresh_failure_cooldown_minutes == 15
    assert s.lookup_lock_max_entries == 1024
    assert s.scoring_compute_enabled is False
    assert s.scoring_public_exposure_enabled is False
    assert s.effective_scoring_public_exposure is False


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

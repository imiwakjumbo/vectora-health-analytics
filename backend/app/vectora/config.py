"""Application configuration (environment-managed, typed, no secrets in code)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="VECTORA_", extra="ignore")

    app_name: str = "VECTORA"
    app_version: str = "0.1.0"
    environment: str = "development"

    database_url: str = "postgresql+psycopg://vectora:vectora@127.0.0.1:5432/vectora"
    db_pool_size: int = 5
    db_max_overflow: int = 5
    statement_timeout_ms: int = 15_000

    raw_data_dir: str = "data/raw"  # raw snapshots live outside git
    export_dir: str = "data/exports"

    # Optional: directory of the built frontend (frontend/dist). When it contains
    # index.html the API process also serves the application (single container deployment).
    frontend_dist: str | None = None

    log_level: str = "INFO"
    log_json: bool = True

    # Public read-only by default. Admin-only endpoints stay disabled unless a
    # token is provided; the token itself is only ever read from the environment.
    admin_token: str | None = None
    cors_allowed_origins: str = "http://localhost:5173"

    # Outbound hosts the adapters may contact (SSRF / typo defence).
    allowed_hosts: str = (
        "fingertips.phe.org.uk,api.beta.ons.gov.uk,download.ons.gov.uk,static.ons.gov.uk,"
        "services1.arcgis.com,api.stats.gov.wales,www.opendata.nhs.scot,"
        "api.worldbank.org,www.arcgis.com"
    )

    max_page_size: int = Field(default=500, le=2000)
    default_page_size: int = Field(default=100, le=500)
    max_observation_rows: int = 50_000  # hard cap per query
    forecast_min_observations: int = 12
    forecast_min_holdout: int = 4
    forecast_min_train: int = 6

    @field_validator("admin_token")
    @classmethod
    def _no_placeholder(cls, v: str | None) -> str | None:
        if v and ("[ghp_" in v or "GITHUB_TOKEN" in v or len(v) < 16):
            raise ValueError("admin_token must be a real secret of >=16 characters")
        return v

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.strip().lower() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Used by tests to re-read the environment."""
    get_settings.cache_clear()

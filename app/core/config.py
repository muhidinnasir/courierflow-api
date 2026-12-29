"""Typed application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_SECRETS = {
    "",
    "change-me",
    "secret",
    "dev-only-change-me-before-deploying-courierflow",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "CourierFlow API"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    database_url: str = "sqlite:///./courierflow.db"
    redis_url: str | None = None

    jwt_secret_key: str = "dev-only-change-me-before-deploying-courierflow"
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "courierflow-api"
    jwt_audience: str = "courierflow-clients"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    cors_origins: str = "http://localhost:3000,http://localhost:8080"

    # Caching & rate limiting (Redis when REDIS_URL is set, in-memory fallback locally)
    tracking_cache_ttl_seconds: int = 30
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 30
    rate_limit_tracking_per_minute: int = 120

    # Optional external LLM adapter (defaults to deterministic grounded local synthesizer)
    llm_provider: Literal["local", "openai_compatible"] = "local"
    llm_api_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None

    @field_validator("access_token_expire_minutes")
    @classmethod
    def validate_access_ttl(cls, value: int) -> int:
        if not 1 <= value <= 120:
            raise ValueError("access_token_expire_minutes must be between 1 and 120")
        return value

    @field_validator("refresh_token_expire_days")
    @classmethod
    def validate_refresh_ttl(cls, value: int) -> int:
        if not 1 <= value <= 90:
            raise ValueError("refresh_token_expire_days must be between 1 and 90")
        return value

    @model_validator(mode="after")
    def enforce_production_secrets(self) -> "Settings":
        if self.app_env in {"staging", "production"}:
            if self.debug:
                raise ValueError("DEBUG must be false in staging and production")
            if self.jwt_secret_key.strip() in _INSECURE_DEFAULT_SECRETS:
                raise ValueError("JWT_SECRET_KEY must be set to a strong non-default secret")
            if len(self.jwt_secret_key.strip()) < 32:
                raise ValueError("JWT_SECRET_KEY must be at least 32 characters in production")
            if self.database_url.startswith("sqlite"):
                raise ValueError("PostgreSQL DATABASE_URL is required in staging and production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

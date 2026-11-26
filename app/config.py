"""Application settings via Pydantic Settings reading environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.constants import (
    DEFAULT_CACHE_TTL_SECONDS,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_RATE_LIMIT_PER_MINUTE,
    HTTP_DEFAULT_TIMEOUT_SECONDS,
)


class Settings(BaseSettings):
    """Strongly-typed application settings loaded from environment or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    app_host: str = Field(default="127.0.0.1", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    debug: bool = Field(default=False, alias="DEBUG")

    # GenAI Settings
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default=DEFAULT_GEMINI_MODEL, alias="GEMINI_MODEL")
    gemini_fallback_model: str = Field(
        default="gemini-3.8-flash", alias="GEMINI_FALLBACK_MODEL"
    )

    # Network & Operational Limits
    http_timeout_seconds: float = Field(
        default=HTTP_DEFAULT_TIMEOUT_SECONDS, alias="HTTP_TIMEOUT_SECONDS"
    )
    rate_limit_per_minute: int = Field(
        default=DEFAULT_RATE_LIMIT_PER_MINUTE, alias="RATE_LIMIT_PER_MINUTE"
    )
    cache_ttl_seconds: int = Field(
        default=DEFAULT_CACHE_TTL_SECONDS, alias="CACHE_TTL_SECONDS"
    )

    @property
    def has_gemini_key(self) -> bool:
        """Check whether a non-empty Gemini API key is configured."""
        return bool(self.gemini_api_key.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton application settings."""
    return Settings()

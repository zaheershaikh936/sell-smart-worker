"""The only place that reads environment variables."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Comma-separated list of browser origins.
    cors_origin: Annotated[list[str], NoDecode] = Field(default=["http://localhost:3000"])
    internal_api_key: SecretStr = Field(min_length=32)
    # Errors are reported to Sentry only when this is set.
    sentry_dsn: SecretStr | None = None
    # Share of requests traced. Default: 1 locally, 0.1 in production.
    sentry_traces_sample_rate: float | None = Field(default=None, ge=0, le=1)
    mongodb_uri: SecretStr | None = None
    redis_url: SecretStr | None = None
    # Main LLM. Groq is the backup and does the web search.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_backup_model: str = "gemini-3.5-flash-lite"
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    # Has its own daily limit, so it still works when the first model is used up.
    groq_backup_model: str = "openai/gpt-oss-20b"
    # How far under the lowest matching price to suggest.
    price_undercut_percent: float = Field(default=1.0, ge=0, le=50)

    @field_validator("cors_origin", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @field_validator("cors_origin")
    @classmethod
    def reject_wildcard(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("list exact origins; '*' is not allowed with credentials")
        return value

    @property
    def cors_origins(self) -> list[str]:
        return self.cors_origin

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()

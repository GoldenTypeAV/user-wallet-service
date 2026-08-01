"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration.

    Values come from environment variables (case-insensitive) with an optional
    ``.env`` file for local development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "user-wallet"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = Field(
        default="postgresql+asyncpg://wallet:wallet@localhost:5432/wallet",
        description="SQLAlchemy async DSN, must use the asyncpg driver.",
    )
    db_echo: bool = False
    db_pool_size: int = Field(default=10, ge=1)
    db_max_overflow: int = Field(default=20, ge=0)
    db_pool_timeout: int = Field(default=30, ge=1)
    db_command_timeout: int = Field(
        default=10,
        ge=1,
        description=(
            "Per-statement timeout in seconds (asyncpg command_timeout). A stuck query is "
            "cancelled instead of holding a row lock indefinitely."
        ),
    )


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()

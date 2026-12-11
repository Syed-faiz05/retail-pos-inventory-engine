from pathlib import Path
from functools import lru_cache
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_FILE = Path(__file__).resolve().parents[4] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_ENV_FILE), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="info", alias="LOG_LEVEL")
    engine_host: str = Field(default="0.0.0.0", alias="ENGINE_HOST")
    engine_port: int = Field(default=8000, alias="ENGINE_PORT")
    # Stored as SecretStr so credentials are never accidentally logged or serialized.
    database_url: SecretStr | None = Field(default=None, alias="DATABASE_URL")
    internal_api_token: SecretStr | None = Field(default=None, alias="INTERNAL_API_TOKEN")
    db_pool_size: int = Field(default=10, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=5, alias="DB_MAX_OVERFLOW")

    def get_normalized_database_url(self) -> str | None:
        if self.database_url is None:
            return None
        raw = self.database_url.get_secret_value()
        if raw.startswith("postgres://"):
            return "postgresql+psycopg://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg://" + raw[len("postgresql://") :]
        return raw


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

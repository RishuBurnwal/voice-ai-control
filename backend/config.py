"""Configuration is supplied by .env (or Docker's env_file injection)."""

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib.parse import urlsplit


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    database_url: SecretStr
    db_connect_timeout: int = Field(default=5, ge=1, le=30)
    db_startup_timeout: int = Field(default=20, ge=1, le=120)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    telephony_provider: str = "twilio"
    public_base_url: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: SecretStr = SecretStr("")
    twilio_phone_number: str = ""
    twilio_audio_test_mode: bool = False
    audio_test_duration_seconds: int = Field(default=60, ge=10, le=300)
    max_audio_test_connections: int = Field(default=20, ge=1, le=100)

    @field_validator("public_base_url")
    @classmethod
    def require_https_origin(cls, value: str) -> str:
        if not value:
            return value
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
                parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
            raise ValueError("PUBLIC_BASE_URL must be an HTTPS origin without credentials or a path")
        return value.rstrip("/")

    @field_validator("database_url")
    @classmethod
    def require_postgres(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(("postgresql://", "postgres://")):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection URL")
        return value

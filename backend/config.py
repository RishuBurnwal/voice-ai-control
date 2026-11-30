"""Configuration from .env; native SQLite default with optional PostgreSQL."""

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib.parse import urlsplit


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    database_url: SecretStr = SecretStr("sqlite:///data/voice-agent.db")
    db_connect_timeout: int = Field(default=5, ge=1, le=30)
    db_startup_timeout: int = Field(default=20, ge=1, le=120)
    db_pool_size: int = Field(default=5, ge=1, le=50)
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    telephony_provider: str = "voipms"
    admin_api_token: SecretStr = SecretStr("")
    # VoIP.ms. The API account drives call detail records; the SIP subaccount is what the
    # browser registers to place and receive calls; the DID is the number callers dial.
    voipms_api_username: str = ""
    voipms_api_password: SecretStr = SecretStr("")
    voipms_did: str = ""
    voipms_sip_username: str = ""
    voipms_sip_password: SecretStr = SecretStr("")
    voipms_sip_server: str = "atlanta.voip.ms"
    # Browsers register over WebSocket, which VoIP.ms serves from ws.voip.ms rather than
    # from the per-city SIP POP that UDP/TLS clients use.
    voipms_sip_websocket_host: str = "ws.voip.ms"
    voipms_sip_websocket_port: int = Field(default=8089, ge=1024, le=65535)
    voipms_timezone: str = ""
    voipms_international_calling: bool = True
    stt_provider: str = "deepgram"
    stt_model: str = "nova-3"
    stt_language: str = "en"
    deepgram_api_key: SecretStr = SecretStr("")
    llm_profiles_json: SecretStr = SecretStr("[]")
    llm_primary_profile: str = ""
    llm_fallback_profile: str = ""
    llm_provider: str = "openai"
    llm_model: str = ""
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    google_api_key: SecretStr = SecretStr("")
    livekit_url: str = ""
    livekit_api_key: SecretStr = SecretStr("")
    livekit_api_secret: SecretStr = SecretStr("")
    livekit_managed_local: bool = False
    voice_port: int = Field(default=7860, ge=1024, le=65535)
    voice_max_sessions: int = Field(default=3, ge=1, le=20)
    voice_vad_stop_seconds: float = Field(default=0.8, ge=0.2, le=2.0)
    voice_recording_enabled: bool = True
    sip_outbound_trunk_id: str = ""
    sip_allowed_numbers: list[str] = []
    openai_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")
    groq_api_key: SecretStr = SecretStr("")
    tts_provider: str = "deepgram"
    tts_model: str = "aura-2-thalia-en"
    cartesia_api_key: SecretStr = SecretStr("")
    cartesia_voice_id: str = ""
    call_session_root: str = "data/call-sessions"
    session_sync_enabled: bool = True
    session_sync_interval_seconds: int = Field(default=60, ge=15, le=3600)
    session_sync_limit: int = Field(default=50, ge=1, le=200)

    @field_validator("livekit_url")
    @classmethod
    def livekit_endpoint(cls, value: str) -> str:
        if not value:
            return value
        parsed = urlsplit(value)
        if (not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.scheme not in ("ws", "wss", "http", "https")
                or (parsed.scheme in ("http", "ws") and parsed.hostname not in ("localhost", "127.0.0.1", "::1"))):
            raise ValueError("LiveKit needs WSS/HTTPS, or loopback WS/HTTP without URL credentials")
        return value.rstrip("/")

    @field_validator("voipms_sip_server")
    @classmethod
    def require_sip_hostname(cls, value: str) -> str:
        """The browser builds `wss://<server>:<port>/ws`, so only a bare hostname is safe."""
        value = value.strip()
        if not value:
            return value
        if any(ch in value for ch in "/:@?# ") or not all(
            part and all(c.isalnum() or c in "-." for c in part) for part in value.split(".")
        ):
            raise ValueError("VOIPMS_SIP_SERVER must be a hostname such as atlanta.voip.ms")
        return value

    @field_validator("database_url")
    @classmethod
    def require_supported_database(cls, value: SecretStr) -> SecretStr:
        url = value.get_secret_value()
        if url.startswith("sqlite:///"):
            from sqlalchemy.engine import make_url
            try:
                parsed = make_url(url)
            except Exception:
                raise ValueError("DATABASE_URL must be a valid SQLite file URL") from None
            if not parsed.database or parsed.database == ":memory:" or parsed.query:
                raise ValueError("SQLite requires a persistent file without URL query parameters")
        elif not url.startswith(("postgresql://", "postgres://")):
            raise ValueError("DATABASE_URL must be a SQLite file or PostgreSQL connection URL")
        return value

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Siber Güvenlik Öğrenme Portalı API"
    app_env: str = "local"
    log_level: str = "INFO"
    database_url: str = (
        "postgresql+asyncpg://portal:portal_dev_password@localhost:5432/portal"
    )
    oidc_issuer_url: str = "http://localhost:8080/realms/siber-portal"
    oidc_audience: str = "portal-api"
    keycloak_admin_client_id: str | None = None
    keycloak_admin_client_secret: SecretStr | None = None
    keycloak_admin_timeout_seconds: float = 5.0
    tutor_provider_mode: str = "unconfigured"
    tutor_max_content_chars: int = 4_000
    tutor_history_messages: int = 20
    tutor_max_context_chars: int = 20_000
    tutor_page_limit: int = 50
    tutor_message_page_limit: int = 100
    tutor_rate_per_minute: int = 10
    tutor_rate_per_day: int = 200
    tutor_provider_timeout_seconds: float = 45.0
    tutor_pending_lease_seconds: int = 90
    # Re-dispatches of a retryable failure with the same client_request_id (contract §3).
    tutor_max_retries: int = 2
    # New conversations per student per rolling day (each one is a stored row).
    tutor_conversations_per_day: int = 50
    cors_allowed_origins: str = ""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()

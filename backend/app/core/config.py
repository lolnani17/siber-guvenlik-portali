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
    cors_allowed_origins: str = ""

    # LLM gateway (Developer A). Model names use LiteLLM's "provider/model" format,
    # e.g. "openai/gpt-4o-mini", "dashscope/qwen-plus", "ollama/qwen2.5:3b".
    llm_tutor_model: str = "openai/gpt-4o-mini"
    llm_fallback_models: list[str] = []
    llm_api_key: SecretStr | None = None
    llm_api_base: str | None = None
    llm_timeout_seconds: float = 60.0
    llm_max_output_tokens: int = 1200  # room for a structured lesson
    # Thinking models (Gemini 3+) spend output tokens on hidden reasoning before the answer.
    # Cloud calls get this effort level plus extra token headroom so the lesson is not cut
    # off before its citations. Empty disables both. Local Ollama calls ignore it.
    llm_reasoning_effort: str | None = "low"
    llm_reasoning_token_headroom: int = 1024
    # Ollama defaults to a small context window that silently truncates the sources.
    llm_context_tokens: int = 8192
    embedding_model: str = "openai/text-embedding-3-small"
    embedding_dimensions: int = 1024
    embedding_api_key: SecretStr | None = None
    embedding_api_base: str | None = None

    # Voice (digital twin stage 3a). "none" disables an endpoint; models stay local.
    voice_stt_provider: str = "none"  # none | faster-whisper
    voice_tts_provider: str = "none"  # none | piper
    voice_whisper_model: str = "small"
    voice_piper_model: str = "models/piper/tr_TR-dfki-medium.onnx"
    voice_espeak_data_dir: str | None = None  # see app/voice/local.py PiperTTS
    voice_max_upload_bytes: int = 5_000_000
    voice_max_seconds: float = 60.0

    # Retrieval
    rag_top_k: int = 6
    rag_min_similarity: float = 0.3

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()

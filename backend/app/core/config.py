import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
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

    # LLM gateway (Developer A). Model names use LiteLLM's "provider/model" format,
    # e.g. "openai/gpt-4o-mini", "dashscope/qwen-plus", "ollama/qwen2.5:3b".
    # Defaults follow docs/decisions.md (K1, K2, K10) so a missing .env key does not
    # silently switch provider, embedding space or refusal threshold.
    llm_tutor_model: str = "gemini/gemini-3.5-flash"
    # Optional dedicated quiz model; when unset, practice quizzes use the tutor model.
    llm_quiz_model: str | None = None
    # Dedicated, explicitly approved local provider and model for rubric suggestions.
    llm_grading_provider: str | None = None
    llm_grading_model: str | None = None
    llm_fallback_models: list[str] = []
    llm_api_key: SecretStr | None = None
    llm_api_base: str | None = None
    # Per cloud attempt. A timed-out attempt ends the answer: its result is unknown, so no
    # fallback runs after it. Hence as long as the whole budget.
    llm_timeout_seconds: float = 40.0
    # Whole answer across all attempts. Must stay below TUTOR_PROVIDER_TIMEOUT_SECONDS
    # (default 45 s); raise both when relying on the slow local fallback model.
    llm_total_timeout_seconds: float = 40.0
    # Optional per-model attempt limit for AI practice quiz generation. When unset,
    # quizzes retain the shared LLM_TIMEOUT_SECONDS behavior.
    quiz_generation_timeout_seconds: float | None = Field(default=None, gt=0)
    # Optional output token budget for AI practice quiz generation. When unset,
    # quizzes use LLM_MAX_OUTPUT_TOKENS (keeping Tutor's 1200-token budget unchanged).
    quiz_max_output_tokens: int | None = Field(default=None, ge=1)
    # AI rubric suggestions (M3, optional). Off by default: the student's text is sent to the
    # configured LLM provider, which needs the institution's KVKK approval for a cloud model.
    assignment_ai_suggestions: bool = False
    assignment_ai_requests_per_minute: int = Field(default=6, ge=1)  # per teacher
    llm_max_output_tokens: int = 1200  # room for a structured lesson
    # Thinking models (Gemini 3+) spend output tokens on hidden reasoning before the answer.
    # Cloud calls get this effort level plus extra token headroom so the lesson is not cut
    # off before its citations. Empty disables both. Local Ollama calls ignore it.
    llm_reasoning_effort: str | None = "low"
    llm_reasoning_token_headroom: int = 1024
    # Ollama defaults to a small context window that silently truncates the sources.
    llm_context_tokens: int = 8192
    embedding_model: str = "ollama/bge-m3"
    embedding_dimensions: int = 1024
    embedding_api_key: SecretStr | None = None
    embedding_api_base: str | None = "http://localhost:11434"

    # Voice (digital twin stage 3a). "none" disables an endpoint; models stay local.
    voice_stt_provider: str = "none"  # none | faster-whisper
    voice_tts_provider: str = "none"  # none | piper | clone
    # Cloned voice (app/voice/clone.py): an engine name and the professor's consent record.
    voice_clone_engine: str | None = None
    voice_clone_consent_file: str | None = None
    # VOICE_CLONE_ENGINE=xtts (app/voice/xtts.py): its own Python and the professor's recordings
    # (one WAV, several separated by ';', or a folder), kept outside Git.
    voice_xtts_python: str | None = None
    voice_xtts_reference: str | None = None
    voice_xtts_timeout_seconds: float = 120.0
    voice_whisper_model: str = "small"
    voice_piper_model: str = "models/piper/tr_TR-dfki-medium.onnx"
    voice_espeak_data_dir: str | None = None  # see app/voice/local.py PiperTTS
    voice_max_upload_bytes: int = 5_000_000
    voice_max_seconds: float = 60.0
    voice_requests_per_minute: int = 20  # per student, transcribing and speaking together

    # Talking avatar (digital twin stage 3b, app/twin/, docs/twin-avatar.md). Needs a CUDA GPU,
    # the voice output above and the professor's consent record with the "twin_video" scope.
    twin_provider: str = "none"  # none | sadtalker
    twin_consent_file: str | None = None  # same record as the cloned voice is fine
    twin_source_image: str | None = None  # the professor's portrait, kept outside Git
    twin_sadtalker_dir: str | None = None
    twin_sadtalker_python: str | None = None
    twin_sadtalker_size: int = 256
    twin_sadtalker_preprocess: str = "crop"
    twin_sadtalker_still: bool = True
    twin_sadtalker_enhancer: str | None = None  # none | gfpgan (sharper, ~2.5x slower)
    # Keep one SadTalker process with its models loaded: ~20 s less per video on an RTX 4060.
    twin_sadtalker_worker: bool = False
    twin_render_timeout_seconds: float = 300.0
    twin_max_chars: int = 300  # longer answers are cut at a sentence end before rendering
    twin_requests_per_minute: int = 2  # per student; one GPU renders one video at a time

    # Retrieval
    rag_top_k: int = 6
    rag_min_similarity: float = 0.33

    model_config = SettingsConfigDict(
        # PORTAL_ENV_FILE (read at start-up) lets an isolated environment such as the classroom
        # demo replace .env entirely, so a missing setting never falls back to a developer value.
        env_file=os.environ.get("PORTAL_ENV_FILE") or Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def quiz_timeout_fits_llm_budget(self) -> "Settings":
        if (
            self.quiz_generation_timeout_seconds is not None
            and self.quiz_generation_timeout_seconds > self.llm_total_timeout_seconds
        ):
            raise ValueError(
                "QUIZ_GENERATION_TIMEOUT_SECONDS must not exceed LLM_TOTAL_TIMEOUT_SECONDS."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

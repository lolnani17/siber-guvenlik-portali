import re
from contextlib import asynccontextmanager

import structlog

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.db.session import engine

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    application = FastAPI(title=settings.app_name, lifespan=lifespan)
    if settings.tutor_provider_mode == "rag":
        # Imported only when enabled: the RAG stack pulls in LiteLLM.
        from app.db.session import SessionFactory
        from app.tutor.provider import RagTutorProvider

        application.state.tutor_provider = RagTutorProvider(SessionFactory)
    if settings.voice_stt_provider == "faster-whisper":
        from app.voice.local import FasterWhisperSTT

        application.state.speech_to_text = FasterWhisperSTT(
            settings.voice_whisper_model, settings.voice_max_seconds
        )
    if settings.voice_tts_provider == "clone":
        from app.voice.clone import build_cloned_voice
        from app.voice.ports import VoiceUnavailable

        try:
            application.state.text_to_speech = build_cloned_voice(
                settings.voice_clone_engine, settings.voice_clone_consent_file, {}
            )
        except VoiceUnavailable as exc:
            # No consent or no engine: offer no voice at all rather than start without it.
            logger.warning("voice_clone_disabled", reason=str(exc))
    if settings.voice_tts_provider == "piper":
        from app.voice.local import PiperTTS

        application.state.text_to_speech = PiperTTS(
            settings.voice_piper_model, settings.voice_espeak_data_dir
        )
    if settings.twin_provider != "none":
        from app.twin.ports import TwinUnavailable
        from app.twin.setup import build_talking_head

        try:
            application.state.talking_head = build_talking_head(settings)
        except TwinUnavailable as exc:
            # No consent, engine or portrait: offer no avatar rather than a wrong or unlabelled one.
            logger.warning("twin_disabled", reason=str(exc))

    @application.exception_handler(StarletteHTTPException)
    async def tutor_http_error(request: Request, exc: StarletteHTTPException):
        if re.match(
            r"^/api/v1/(?:quizzes(?:/|$)|quiz-attempts(?:/|$)|assignments(?:/|$)|assignment-submissions(?:/|$)|courses/[^/]+/(?:quizzes|practice-quizzes|progress|assignments)(?:/|$))",
            request.url.path,
        ):
            problem_domain = (
                "assignment" if "/assignment" in request.url.path
                else "progress" if "/progress/" in request.url.path else "quiz"
            )
            codes = {
                401: "unauthorized",
                403: "insufficient_role",
                404: "resource_not_found",
                409: "quiz_conflict",
                422: "validation_error",
                429: "rate_limited",
            }
            code = getattr(exc, "problem_code", codes.get(exc.status_code, "quiz_error"))
            content = {
                "type": f"urn:portal:{problem_domain}:error:{code}",
                "title": code.replace("_", " ").title(),
                "status": exc.status_code,
                "detail": exc.detail,
                "code": code,
                "instance": request.url.path,
            }
            if hasattr(exc, "retryable"):
                content["retryable"] = bool(exc.retryable)
            return JSONResponse(
                status_code=exc.status_code,
                content=content,
                headers=exc.headers,
                media_type="application/problem+json",
            )
        if not request.url.path.startswith("/api/v1/tutor"):
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail},
                                headers=exc.headers)
        codes = {
            401: "unauthorized", 403: "student_role_required", 404: "resource_not_found",
            409: "idempotency_key_reused", 422: "validation_error", 429: "tutor_rate_limited",
            502: "tutor_provider_error", 504: "tutor_provider_timeout",
        }
        code = codes.get(exc.status_code, "tutor_provider_unavailable")
        if exc.status_code == 503:
            code = "tutor_provider_rate_limited" if exc.headers and "Retry-After" in exc.headers else "tutor_provider_unavailable"
        content = {
            "type": f"urn:portal:tutor:error:{code}", "title": code.replace("_", " ").title(),
            "status": exc.status_code, "detail": exc.detail, "code": code,
            "instance": request.url.path,
        }
        return JSONResponse(status_code=exc.status_code, content=content,
                            headers=exc.headers, media_type="application/problem+json")

    @application.exception_handler(RequestValidationError)
    async def tutor_validation_error(request: Request, exc: RequestValidationError):
        if re.match(
            r"^/api/v1/(?:quizzes(?:/|$)|quiz-attempts(?:/|$)|assignments(?:/|$)|assignment-submissions(?:/|$)|courses/[^/]+/(?:quizzes|practice-quizzes|progress|assignments)(?:/|$))",
            request.url.path,
        ):
            problem_domain = (
                "assignment" if "/assignment" in request.url.path
                else "progress" if "/progress/" in request.url.path else "quiz"
            )
            content = {
                "type": f"urn:portal:{problem_domain}:error:validation_error",
                "title": "Validation Error",
                "status": 422,
                "detail": "The request does not match the Assignment API contract." if problem_domain == "assignment" else "The request does not match the Quiz API contract.",
                "code": "validation_error",
                "instance": request.url.path,
            }
            return JSONResponse(
                status_code=422,
                content=content,
                media_type="application/problem+json",
            )
        if not request.url.path.startswith("/api/v1/tutor"):
            return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors())})
        content = {
            "type": "urn:portal:tutor:error:validation_error", "title": "Validation Error",
            "status": 422, "detail": "The request does not match the tutor API contract.",
            "code": "validation_error", "instance": request.url.path,
        }
        return JSONResponse(status_code=422, content=content, media_type="application/problem+json")
    origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]
    if origins:
        application.add_middleware(
            CORSMiddleware, allow_origins=origins, allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        )
    application.include_router(api_router)
    register_error_handlers(application)
    return application


app = create_app()

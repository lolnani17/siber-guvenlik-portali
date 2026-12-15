"""Single entry point for every LLM and embedding call (architecture §0.2, D5).

Other modules must call ``complete`` / ``embed`` instead of importing a provider SDK.
Switching provider or moving to a local model is a configuration change only.
"""

import asyncio
import copy
import math
import re
import socket
import time
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from importlib import resources

import httpx
import litellm
import structlog

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

TASK_TEMPERATURE = {"tutor": 0.2, "question_gen": 0.7, "grading": 0.0, "twin": 0.4}
EMBEDDING_BATCH_SIZE = 64
DEFAULT_RETRY_AFTER_SECONDS = 30
MAX_RETRY_AFTER_SECONDS = 300

litellm.drop_params = True
litellm.telemetry = False


class LLMError(RuntimeError):
    pass


class LLMOutcomeUnknown(LLMError):
    """The request may have reached the provider, which may have generated an answer we never
    received. Nothing may send this question to any model again without the student asking."""


class LLMTimeout(LLMOutcomeUnknown):
    """No answer in time; the provider may still have processed the request."""


class LLMRateLimited(LLMError):
    def __init__(self, retry_after: int = DEFAULT_RETRY_AFTER_SECONDS) -> None:
        super().__init__("LLM provider rate limit.")
        self.retry_after = retry_after


@dataclass(frozen=True)
class Prompt:
    task: str
    version: str
    text: str


@dataclass(frozen=True)
class Completion:
    text: str
    model: str
    prompt_version: str | None
    tokens_in: int | None
    tokens_out: int | None
    latency_ms: int
    finish_reason: str | None = None


@lru_cache
def load_prompt(task: str, version: str = "v1") -> Prompt:
    text = resources.files("app.llm").joinpath(f"prompts/{task}/{version}.md").read_text("utf-8")
    return Prompt(task=task, version=version, text=text.strip())


def _secret(value) -> str | None:
    return value.get_secret_value() if value is not None else None


def grading_model(settings: Settings) -> str:
    provider = settings.llm_grading_provider
    model = settings.llm_grading_model or ""
    # The deployment operator opts into the local provider and an installed local model.
    if (
        provider != "ollama_chat"
        or not re.fullmatch(r"ollama_chat/[a-zA-Z0-9][a-zA-Z0-9_.-]*(?::[a-zA-Z0-9_.-]+)?", model)
        or model.lower().endswith("-cloud")
        or model.lower().endswith(":cloud")
    ):
        raise LLMError("No approved local grading provider and model are configured.")
    return model


def _model_for(task: str, settings: Settings) -> str:
    if task == "tutor":
        return settings.llm_tutor_model
    if task == "grading":
        return grading_model(settings)
    raise LLMError(f"No model configured for task '{task}'.")


OLLAMA_DEFAULT_BASE = "http://localhost:11434"


def _attempts(task: str, settings: Settings) -> list[tuple[str, dict]]:
    """Primary model first, then fallbacks. A local Ollama fallback gets its own base URL and
    no key, so the tutor keeps working offline or when the provider key is missing."""
    shared = {
        "temperature": TASK_TEMPERATURE[task],
        "max_tokens": settings.llm_max_output_tokens,
        # The OpenAI SDK otherwise resends on a dropped connection or timeout, unseen by us.
        "max_retries": 0,
    }
    if task == "grading":
        return [(
            _model_for(task, settings),
            {
                **shared,
                "api_base": "http://127.0.0.1:11434",
                "num_ctx": settings.llm_context_tokens,
                "timeout": max(settings.llm_timeout_seconds, 180.0),
            },
        )]
    fallbacks = settings.llm_fallback_models
    attempts = []
    for position, model in enumerate([_model_for(task, settings), *fallbacks]):
        options = dict(shared)
        if model.startswith("ollama"):
            options["num_ctx"] = settings.llm_context_tokens
            base = settings.llm_api_base if position == 0 else None
            options["api_base"] = base or OLLAMA_DEFAULT_BASE
            # Local models are slow on laptops; the cloud timeout would cut lessons short.
            options["timeout"] = max(settings.llm_timeout_seconds, 180.0)
        elif settings.llm_api_key is None or not _secret(settings.llm_api_key):
            # A cloud model without a key can only fail, and LiteLLM takes ~15 s to say so.
            continue
        else:
            options["api_key"] = _secret(settings.llm_api_key)
            if settings.llm_reasoning_effort:
                options["reasoning_effort"] = settings.llm_reasoning_effort
                options["max_tokens"] += settings.llm_reasoning_token_headroom
            options["api_base"] = settings.llm_api_base
            options["timeout"] = settings.llm_timeout_seconds
        attempts.append((model, options))
    return attempts


# Evidence that the connection never opened, so no request bytes were sent. Probed against
# real sockets: LiteLLM keeps these in the exception chain for every provider we use, under
# provider-specific wrappers whose own type and status (often 500) say nothing about this.
_NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, ConnectionRefusedError, socket.gaierror)
# The provider answered and refused, so no answer exists anywhere. 500, 502 and 504 are not here:
# they may come from a proxy, or after the model ran.
_REFUSED = (
    litellm.BadRequestError,
    litellm.AuthenticationError,
    litellm.PermissionDeniedError,
    litellm.NotFoundError,
)


def _response_format_for(model: str, response_format: dict) -> dict:
    """Per-provider spelling of a structured-output request.

    Callers pass the Gemini form (``json_object`` + ``response_schema``). LiteLLM's Ollama
    adapter ignores ``response_schema`` and sends only ``format=json``, so the model never sees
    the schema. Ollama enforces a schema only from the ``json_schema`` form.
    """
    schema = response_format.get("response_schema")
    if model.startswith("gemini/") and response_format.get("type") == "json_object" and isinstance(schema, dict):
        simplified = copy.deepcopy(response_format)
        def simplify(node: object) -> None:
            if isinstance(node, dict):
                if node.get("type") == "array":
                    node.pop("minItems", None)
                    node.pop("maxItems", None)
                properties = node.get("properties", {})
                for name in ("document_id", "chunk_id"):
                    if isinstance(properties, dict) and isinstance(properties.get(name), dict):
                        properties[name].pop("enum", None)
                for value in node.values():
                    simplify(value)
            elif isinstance(node, list):
                for value in node:
                    simplify(value)
        simplify(simplified["response_schema"])
        return simplified
    if model.startswith("ollama") and response_format.get("type") == "json_object" and isinstance(schema, dict):
        return {
            "type": "json_schema",
            "json_schema": {"name": "structured_output", "strict": True, "schema": schema},
        }
    return response_format


def _exception_chain(exc: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def _classify(exc: Exception) -> LLMError:
    """Map a provider exception to a typed error without keeping its text, which may echo the
    prompt or the request. Anything not proven to have produced no answer counts as unknown."""
    if any(isinstance(link, _NOT_SENT) for link in _exception_chain(exc)):
        return LLMError("LLM provider could not be reached.")
    if isinstance(exc, litellm.RateLimitError):
        headers = getattr(getattr(exc, "response", None), "headers", None) or {}
        try:
            seconds = int(headers.get("retry-after"))
            return LLMRateLimited(min(MAX_RETRY_AFTER_SECONDS, max(1, seconds)))
        except (TypeError, ValueError):  # missing, or the HTTP-date form
            return LLMRateLimited()
    if isinstance(exc, _REFUSED):
        return LLMError("LLM provider refused the request.")
    if isinstance(exc, (TimeoutError, litellm.Timeout)):
        return LLMTimeout("LLM provider call timed out.")
    return LLMOutcomeUnknown("LLM provider call ended without a known result.")


def _remaining(deadline: float, task: str, model: str) -> float | None:
    """Seconds left for the next attempt, or None when the overall budget is spent."""
    remaining = deadline - time.monotonic()
    if remaining < 1:
        logger.warning("llm_deadline_exhausted", task=task, skipped_model=model)
        return None
    return remaining


async def complete(
    messages: list[dict[str, str]],
    task: str,
    *,
    prompt_version: str | None = None,
    settings: Settings | None = None,
    response_format: dict | None = None,
    request_timeout_seconds: float | None = None,
) -> Completion:
    settings = settings or get_settings()
    if request_timeout_seconds is not None and (
        not math.isfinite(request_timeout_seconds) or request_timeout_seconds <= 0
    ):
        raise ValueError("request_timeout_seconds must be a finite positive value.")
    started = time.perf_counter()
    deadline = time.monotonic() + settings.llm_total_timeout_seconds
    failure = LLMError("No LLM model is configured.")
    for model, options in _attempts(task, settings):
        remaining = _remaining(deadline, task, model)
        if remaining is None:
            # Every earlier attempt failed for certain, and this one was never sent.
            raise failure
        if request_timeout_seconds is not None:
            options["timeout"] = min(request_timeout_seconds, remaining)
        else:
            options["timeout"] = min(options["timeout"], remaining)
        if response_format is not None:
            # Callers opt in per request; Tutor and other existing callers are unchanged.
            options["response_format"] = _response_format_for(model, response_format)
        attempt_started = time.perf_counter()
        attempt_started_at = datetime.now(UTC).isoformat(timespec="milliseconds")
        applied_timeout = options["timeout"]
        provider = model.partition("/")[0]
        logger.info(
            "llm_call_started",
            task=task,
            provider=provider,
            model=model,
            call_started_at_utc=attempt_started_at,
            applied_timeout_seconds=applied_timeout,
            request_timeout_seconds=request_timeout_seconds,
            structured_output=response_format is not None,
        )
        timeout_scope = asyncio.timeout(applied_timeout)
        try:
            async with timeout_scope:
                response = await litellm.acompletion(model=model, messages=messages, **options)
        except Exception as exc:  # provider errors vary; never log message content or keys
            call_finished_at = datetime.now(UTC).isoformat(timespec="milliseconds")
            timed_out = timeout_scope.expired() or isinstance(exc, (TimeoutError, litellm.Timeout))
            timeout_layer = (
                "gateway_asyncio" if timeout_scope.expired()
                else "litellm_or_provider" if timed_out
                else None
            )
            logger.warning(
                "llm_call_failed",
                task=task,
                provider=provider,
                model=model,
                error_class=type(exc).__name__,
                timeout_layer=timeout_layer,
                applied_timeout_seconds=applied_timeout,
                request_timeout_seconds=request_timeout_seconds,
                model_response_received=False,
                call_started_at_utc=attempt_started_at,
                call_finished_at_utc=call_finished_at,
                duration_ms=max(0, int((time.perf_counter() - attempt_started) * 1000)),
            )
            failure = _classify(exc)
            if isinstance(failure, LLMOutcomeUnknown):
                raise failure from exc  # a fallback would generate a second answer
            continue
        content = response.choices[0].message.content
        text = content.strip() if isinstance(content, str) else ""
        if text:
            break
        # Must not reach the student as "not in the course sources": nothing was checked.
        logger.warning("llm_empty_answer", task=task, model=model)
        if response_format is not None:
            # A provider response was received. Do not trigger a second generation/fallback;
            # let the opted-in structured-output caller classify and persist it as terminal.
            latency_ms = int((time.perf_counter() - started) * 1000)
            usage = getattr(response, "usage", None)
            result = Completion(
                text="",
                model=model,
                prompt_version=prompt_version,
                tokens_in=getattr(usage, "prompt_tokens", None),
                tokens_out=getattr(usage, "completion_tokens", None),
                latency_ms=latency_ms,
                finish_reason=getattr(response.choices[0], "finish_reason", None),
            )
            _log_call(
                task, result, provider=provider, call_started_at_utc=attempt_started_at,
                call_finished_at_utc=datetime.now(UTC).isoformat(timespec="milliseconds"),
                attempt_latency_ms=max(0, int((time.perf_counter() - attempt_started) * 1000)),
                applied_timeout_seconds=applied_timeout,
            )
            return result
        failure = LLMError("LLM returned an empty answer.")
    else:
        raise failure

    latency_ms = int((time.perf_counter() - started) * 1000)
    usage = getattr(response, "usage", None)
    result = Completion(
        text=text,
        model=model,
        prompt_version=prompt_version,
        tokens_in=getattr(usage, "prompt_tokens", None),
        tokens_out=getattr(usage, "completion_tokens", None),
        latency_ms=latency_ms,
        finish_reason=getattr(response.choices[0], "finish_reason", None),
    )
    _log_call(
        task, result, provider=provider, call_started_at_utc=attempt_started_at,
        call_finished_at_utc=datetime.now(UTC).isoformat(timespec="milliseconds"),
        attempt_latency_ms=max(0, int((time.perf_counter() - attempt_started) * 1000)),
        applied_timeout_seconds=applied_timeout,
    )
    return result


async def stream(
    messages: list[dict[str, str]],
    task: str,
    *,
    prompt_version: str | None = None,
    settings: Settings | None = None,
) -> AsyncIterator[str | Completion]:
    """Yield text deltas, then one final ``Completion`` with the full text and usage.

    Falls back to the next model only if a model fails before its first token; a failure
    mid-answer raises, since the student has already seen part of it."""
    settings = settings or get_settings()
    started = time.perf_counter()
    deadline = time.monotonic() + settings.llm_total_timeout_seconds
    failure = LLMError("No LLM model is configured.")
    for model, options in _attempts(task, settings):
        remaining = _remaining(deadline, task, model)
        if remaining is None:
            raise failure
        options["timeout"] = min(options["timeout"], remaining)
        parts: list[str] = []
        usage = None
        try:
            async with asyncio.timeout(options["timeout"]):
                response = await litellm.acompletion(
                    model=model,
                    messages=messages,
                    stream=True,
                    stream_options={"include_usage": True},
                    **options,
                )
                async for chunk in response:
                    usage = getattr(chunk, "usage", None) or usage
                    delta = chunk.choices[0].delta.content if chunk.choices else None
                    if delta:
                        parts.append(delta)
                        yield delta
        except Exception as exc:
            logger.warning("llm_stream_failed", task=task, model=model, error=type(exc).__name__)
            if parts:
                raise LLMOutcomeUnknown("LLM stream broke mid-answer.") from exc
            failure = _classify(exc)
            if isinstance(failure, LLMOutcomeUnknown):
                raise failure from exc
            continue
        result = Completion(
            text="".join(parts).strip(),
            model=model,
            prompt_version=prompt_version,
            tokens_in=getattr(usage, "prompt_tokens", None),
            tokens_out=getattr(usage, "completion_tokens", None),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        _log_call(task, result)
        yield result
        return
    raise failure


def _log_call(
    task: str,
    result: Completion,
    *,
    provider: str | None = None,
    call_started_at_utc: str | None = None,
    call_finished_at_utc: str | None = None,
    attempt_latency_ms: int | None = None,
    applied_timeout_seconds: float | None = None,
) -> None:
    logger.info(
        "llm_call",
        task=task,
        provider=provider,
        model=result.model,
        call_started_at_utc=call_started_at_utc,
        call_finished_at_utc=call_finished_at_utc,
        attempt_latency_ms=attempt_latency_ms,
        applied_timeout_seconds=applied_timeout_seconds,
        model_response_received=True,
        prompt_version=result.prompt_version,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
        latency_ms=result.latency_ms,
    )


async def embed(texts: list[str], *, settings: Settings | None = None) -> list[list[float]]:
    settings = settings or get_settings()
    api_key = _secret(settings.embedding_api_key) or _secret(settings.llm_api_key)
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        batch = texts[start : start + EMBEDDING_BATCH_SIZE]
        try:
            response = await litellm.aembedding(
                model=settings.embedding_model,
                input=batch,
                dimensions=settings.embedding_dimensions,
                api_key=api_key,
                api_base=settings.embedding_api_base,
                timeout=settings.llm_timeout_seconds,
            )
        except Exception as exc:
            logger.warning(
                "embedding_call_failed", model=settings.embedding_model, error=type(exc).__name__
            )
            failure = _classify(exc)
            # Embeddings produce no answer, so repeating one cannot create a second reply.
            if type(failure) is LLMOutcomeUnknown:
                raise LLMError("Embedding provider call failed.") from exc
            raise failure from exc
        for item in sorted(response.data, key=lambda d: d["index"]):
            vector = item["embedding"]
            if len(vector) != settings.embedding_dimensions:
                raise LLMError(
                    f"Embedding size {len(vector)} != configured {settings.embedding_dimensions}."
                )
            vectors.append(vector)
    return vectors

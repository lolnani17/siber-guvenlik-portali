"""Single entry point for every LLM and embedding call (architecture §0.2, D5).

Other modules must call ``complete`` / ``embed`` instead of importing a provider SDK.
Switching provider or moving to a local model is a configuration change only.
"""

import time
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

import litellm
import structlog

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

TASK_TEMPERATURE = {"tutor": 0.2, "question_gen": 0.7, "grading": 0.0, "twin": 0.4}
EMBEDDING_BATCH_SIZE = 64

litellm.drop_params = True
litellm.telemetry = False


class LLMError(RuntimeError):
    pass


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


@lru_cache
def load_prompt(task: str, version: str = "v1") -> Prompt:
    text = resources.files("app.llm").joinpath(f"prompts/{task}/{version}.md").read_text("utf-8")
    return Prompt(task=task, version=version, text=text.strip())


def _secret(value) -> str | None:
    return value.get_secret_value() if value is not None else None


def _model_for(task: str, settings: Settings) -> str:
    if task == "tutor":
        return settings.llm_tutor_model
    raise LLMError(f"No model configured for task '{task}'.")


async def complete(
    messages: list[dict[str, str]],
    task: str,
    *,
    prompt_version: str | None = None,
    settings: Settings | None = None,
) -> Completion:
    settings = settings or get_settings()
    model = _model_for(task, settings)
    started = time.perf_counter()
    try:
        response = await litellm.acompletion(
            model=model,
            messages=messages,
            temperature=TASK_TEMPERATURE[task],
            max_tokens=settings.llm_max_output_tokens,
            timeout=settings.llm_timeout_seconds,
            api_key=_secret(settings.llm_api_key),
            api_base=settings.llm_api_base,
            fallbacks=settings.llm_fallback_models or None,
        )
    except Exception as exc:  # provider errors vary; never log message content or keys
        logger.warning("llm_call_failed", task=task, model=model, error=type(exc).__name__)
        raise LLMError("LLM provider call failed.") from exc

    latency_ms = int((time.perf_counter() - started) * 1000)
    usage = getattr(response, "usage", None)
    result = Completion(
        text=(response.choices[0].message.content or "").strip(),
        model=getattr(response, "model", None) or model,
        prompt_version=prompt_version,
        tokens_in=getattr(usage, "prompt_tokens", None),
        tokens_out=getattr(usage, "completion_tokens", None),
        latency_ms=latency_ms,
    )
    logger.info(
        "llm_call",
        task=task,
        model=result.model,
        prompt_version=prompt_version,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
        latency_ms=latency_ms,
    )
    return result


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
            raise LLMError("Embedding provider call failed.") from exc
        for item in sorted(response.data, key=lambda d: d["index"]):
            vector = item["embedding"]
            if len(vector) != settings.embedding_dimensions:
                raise LLMError(
                    f"Embedding size {len(vector)} != configured {settings.embedding_dimensions}."
                )
            vectors.append(vector)
    return vectors

from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.llm import gateway


def _response(text):
    message = SimpleNamespace(content=text)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=None)


@pytest.mark.anyio
async def test_falls_back_to_local_model_without_sending_the_cloud_key(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key="cloud-secret",
        llm_fallback_models=["ollama_chat/gemma3:4b"],
    )
    calls = []

    async def acompletion(model, messages, **options):
        calls.append((model, options))
        if model.startswith("gemini"):
            raise ConnectionError("offline")
        return _response("yerel cevap [1]")

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    result = await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)

    assert result.model == "ollama_chat/gemma3:4b" and result.text == "yerel cevap [1]"
    local_options = calls[1][1]
    assert "api_key" not in local_options
    assert local_options["api_base"] == gateway.OLLAMA_DEFAULT_BASE


@pytest.mark.anyio
async def test_all_models_failing_raises_llm_error(monkeypatch):
    async def acompletion(*_args, **_kwargs):
        raise TimeoutError

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    with pytest.raises(gateway.LLMError):
        await gateway.complete(
            [{"role": "user", "content": "x"}], "tutor", settings=Settings(_env_file=None)
        )


def test_cloud_model_without_a_key_is_skipped():
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key=None,
        llm_fallback_models=["ollama_chat/gemma3:4b"],
    )
    assert [model for model, _ in gateway._attempts("tutor", settings)] == ["ollama_chat/gemma3:4b"]


def test_cloud_model_gets_reasoning_effort_and_headroom_but_local_does_not():
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key="cloud-secret",
        llm_fallback_models=["ollama_chat/gemma3:4b"],
        llm_max_output_tokens=1200,
        llm_reasoning_effort="low",
        llm_reasoning_token_headroom=1024,
    )
    (_, cloud), (_, local) = gateway._attempts("tutor", settings)
    assert cloud["reasoning_effort"] == "low" and cloud["max_tokens"] == 2224
    assert "reasoning_effort" not in local and local["max_tokens"] == 1200


def test_empty_reasoning_effort_disables_it():
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key="cloud-secret",
        llm_reasoning_effort="",
        llm_fallback_models=[],  # importing litellm loads the developer's .env into os.environ
        llm_max_output_tokens=1200,
    )
    [(_, cloud)] = gateway._attempts("tutor", settings)
    assert "reasoning_effort" not in cloud and cloud["max_tokens"] == 1200


@pytest.mark.anyio
async def test_hanging_cloud_model_leaves_time_for_the_fallback(monkeypatch):
    import asyncio

    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key="cloud-secret",
        llm_fallback_models=["ollama_chat/gemma3:4b"],
        llm_timeout_seconds=0.2,
        llm_total_timeout_seconds=5,
    )

    async def acompletion(model, messages, **options):
        if model.startswith("gemini"):
            await asyncio.sleep(30)  # hangs instead of failing fast
        return _response("yerel cevap [1]")

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    result = await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)
    assert result.model == "ollama_chat/gemma3:4b"


@pytest.mark.anyio
async def test_overall_deadline_skips_remaining_models(monkeypatch):
    import asyncio

    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key="cloud-secret",
        llm_fallback_models=["ollama_chat/gemma3:4b"],
        llm_timeout_seconds=1.5,
        llm_total_timeout_seconds=1.5,
    )
    calls = []

    async def acompletion(model, messages, **options):
        calls.append(model)
        await asyncio.sleep(30)

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    with pytest.raises(gateway.LLMError):
        await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)
    assert calls == ["gemini/gemini-3.5-flash"]  # no time left to start the local model


def _rate_limit(headers=None):
    error = gateway.litellm.RateLimitError("quota", llm_provider="gemini", model="m")
    error.response = SimpleNamespace(headers=headers or {})
    return error


@pytest.mark.parametrize(
    ("exc", "expected", "retry_after"),
    [
        (TimeoutError(), gateway.LLMTimeout, None),
        (_rate_limit({"retry-after": "12"}), gateway.LLMRateLimited, 12),
        (_rate_limit({"retry-after": "86400"}), gateway.LLMRateLimited, gateway.MAX_RETRY_AFTER_SECONDS),
        (_rate_limit({"retry-after": "Fri, 06 Nov 2026 10:00:00 GMT"}), gateway.LLMRateLimited,
         gateway.DEFAULT_RETRY_AFTER_SECONDS),
        (_rate_limit(), gateway.LLMRateLimited, gateway.DEFAULT_RETRY_AFTER_SECONDS),
        (ConnectionError("secret prompt text"), gateway.LLMError, None),
    ],
)
def test_provider_exceptions_become_typed_errors_without_their_text(exc, expected, retry_after):
    classified = gateway._classify(exc)
    assert type(classified) is expected
    assert "secret" not in str(classified)
    if retry_after is not None:
        assert classified.retry_after == retry_after


@pytest.mark.anyio
async def test_the_last_models_failure_decides_the_error(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/a",
        llm_api_key="key",
        llm_fallback_models=["gemini/b"],
    )

    async def acompletion(model, **_kwargs):
        raise ConnectionError if model == "gemini/a" else _rate_limit()

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    with pytest.raises(gateway.LLMRateLimited):
        await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)


@pytest.mark.anyio
async def test_empty_answer_tries_the_next_model_then_fails(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/a",
        llm_api_key="key",
        llm_fallback_models=["gemini/b"],
    )
    answers = {"gemini/a": "  ", "gemini/b": "cevap [1]"}

    async def acompletion(model, **_kwargs):
        return _response(answers[model])

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    result = await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)
    assert (result.model, result.text) == ("gemini/b", "cevap [1]")

    answers["gemini/b"] = None
    with pytest.raises(gateway.LLMError):
        await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)


@pytest.mark.anyio
async def test_no_usable_model_is_an_error_not_a_crash():
    settings = Settings(_env_file=None, llm_tutor_model="gemini/a", llm_api_key=None)
    with pytest.raises(gateway.LLMError):
        await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)

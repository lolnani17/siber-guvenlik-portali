import asyncio
from types import SimpleNamespace

import httpx
import litellm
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
            raise httpx.ConnectError("offline")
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


def test_quiz_timeout_configuration_must_fit_total_budget():
    settings = Settings(
        _env_file=None,
        llm_total_timeout_seconds=140,
        quiz_generation_timeout_seconds=90,
    )
    assert settings.quiz_generation_timeout_seconds == 90
    with pytest.raises(ValueError, match="QUIZ_GENERATION_TIMEOUT_SECONDS"):
        Settings(
            _env_file=None,
            llm_total_timeout_seconds=40,
            quiz_generation_timeout_seconds=90,
        )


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
async def test_complete_forwards_opt_in_response_format_and_finish_reason(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key="test-only",
        llm_fallback_models=[],
    )
    response_format = {"type": "json_object", "response_schema": {"type": "object"}}
    captured = {}

    async def acompletion(model, messages, **options):
        captured.update(options)
        response = _response('{"questions": []}')
        response.choices[0].finish_reason = "stop"
        return response

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    result = await gateway.complete(
        [{"role": "user", "content": "synthetic"}],
        "tutor",
        settings=settings,
        response_format=response_format,
    )

    assert captured["response_format"] == response_format
    assert result.text == '{"questions": []}'
    assert result.finish_reason == "stop"


_QUIZ_SCHEMA = {
    "type": "object",
    "properties": {"questions": {"type": "array", "items": {"type": "object"}}},
    "required": ["questions"],
}


@pytest.mark.anyio
async def test_ollama_gets_json_schema_while_gemini_keeps_response_schema(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key="test-only",
        llm_fallback_models=["ollama_chat/qwen2.5:3b"],
    )
    gemini_format = {"type": "json_object", "response_schema": _QUIZ_SCHEMA}
    seen = {}

    async def acompletion(model, messages, **options):
        seen[model] = options["response_format"]
        if model.startswith("gemini"):
            raise httpx.ConnectError("offline")  # certain failure: falls back to Ollama
        return _response('{"questions": []}')

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    await gateway.complete(
        [{"role": "user", "content": "x"}], "tutor", settings=settings, response_format=gemini_format
    )

    assert seen["gemini/gemini-3.5-flash"] == gemini_format
    assert seen["ollama_chat/qwen2.5:3b"] == {
        "type": "json_schema",
        "json_schema": {"name": "structured_output", "strict": True, "schema": _QUIZ_SCHEMA},
    }


def test_response_format_without_schema_is_passed_through_for_ollama():
    plain = {"type": "json_object"}
    assert gateway._response_format_for("ollama_chat/qwen2.5:3b", plain) is plain
    already = {"type": "json_schema", "json_schema": {"name": "x", "schema": {}}}
    assert gateway._response_format_for("ollama_chat/qwen2.5:3b", already) is already


def test_gemini_quiz_schema_simplification_does_not_mutate_original():
    original = {"type": "json_object", "response_schema": {
        "type": "array", "minItems": 5, "maxItems": 5,
        "items": {"type": "object", "properties": {
            "document_id": {"type": "string", "enum": ["doc"]},
            "chunk_id": {"type": "string", "enum": ["chunk"]},
            "difficulty": {"type": "string", "enum": ["easy", "hard"]},
        }},
    }}
    result = gateway._response_format_for("gemini/gemini-3.5-flash", original)
    schema = result["response_schema"]
    assert "minItems" not in schema and "maxItems" not in schema
    assert schema["items"]["properties"]["document_id"] == {"type": "string"}
    assert schema["items"]["properties"]["chunk_id"] == {"type": "string"}
    assert schema["items"]["properties"]["difficulty"]["enum"] == ["easy", "hard"]
    assert original["response_schema"]["minItems"] == 5
    assert original["response_schema"]["items"]["properties"]["chunk_id"]["enum"] == ["chunk"]


@pytest.mark.anyio
async def test_quiz_timeout_override_reaches_litellm_and_gateway_without_waiting(monkeypatch):
    settings = _two_cloud_models(
        llm_timeout_seconds=40,
        llm_total_timeout_seconds=140,
    )
    captured = {}
    real_timeout = asyncio.timeout
    perf_values = iter([0.0, 0.0, 50.0, 50.0])

    def recording_timeout(seconds):
        captured["gateway_timeout"] = seconds
        return real_timeout(seconds)

    async def acompletion(model, messages, **options):
        captured.update(
            model=model,
            litellm_timeout=options["timeout"],
            max_retries=options["max_retries"],
        )
        return _response('{"questions": []}')

    monkeypatch.setattr(gateway.asyncio, "timeout", recording_timeout)
    monkeypatch.setattr(gateway.time, "perf_counter", lambda: next(perf_values))
    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)

    result = await gateway.complete(
        [{"role": "user", "content": "synthetic test prompt"}],
        "tutor",
        settings=settings,
        response_format={"type": "json_object"},
        request_timeout_seconds=90,
    )

    assert result.text == '{"questions": []}'
    assert result.latency_ms == 50_000  # simulated; no 50-second sleep
    assert captured == {
        "gateway_timeout": 90,
        "model": "gemini/a",
        "litellm_timeout": 90,
        "max_retries": 0,
    }


@pytest.mark.anyio
async def test_quiz_gateway_timeout_is_terminal_and_logs_safe_layer(monkeypatch):
    settings = _two_cloud_models(
        llm_timeout_seconds=40,
        llm_total_timeout_seconds=140,
    )
    events = []
    calls = []

    class FakeLogger:
        def info(self, event, **fields):
            events.append((event, fields))

        def warning(self, event, **fields):
            events.append((event, fields))

    class ExpiredTimeout:
        def __init__(self, seconds):
            self.seconds = seconds

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            if exc_type is None:
                raise TimeoutError()
            return False

        def expired(self):
            return True

    async def acompletion(model, **options):
        calls.append(model)
        assert options["timeout"] == 90
        return _response('{"questions": []}')

    monkeypatch.setattr(gateway, "logger", FakeLogger())
    monkeypatch.setattr(gateway.asyncio, "timeout", ExpiredTimeout)
    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)

    with pytest.raises(gateway.LLMTimeout):
        await gateway.complete(
            [{"role": "user", "content": "synthetic test prompt"}],
            "tutor",
            settings=settings,
            response_format={"type": "json_object"},
            request_timeout_seconds=90,
        )

    failure = next(fields for event, fields in events if event == "llm_call_failed")
    assert calls == ["gemini/a"]  # no retry or fallback after timeout
    assert failure["timeout_layer"] == "gateway_asyncio"
    assert failure["applied_timeout_seconds"] == 90
    assert failure["model_response_received"] is False
    assert failure["error_class"] == "TimeoutError"
    assert failure["duration_ms"] >= 0
    assert "synthetic test prompt" not in repr(events)
    for _, fields in events:
        assert not {"prompt", "messages", "api_key", "token", "response", "content"} & fields.keys()


@pytest.mark.anyio
async def test_litellm_timeout_is_distinguished_from_gateway_deadline(monkeypatch):
    settings = _two_cloud_models(llm_timeout_seconds=40, llm_total_timeout_seconds=140)
    events = []
    calls = []

    class FakeLogger:
        def info(self, event, **fields):
            events.append((event, fields))

        def warning(self, event, **fields):
            events.append((event, fields))

    async def acompletion(model, **options):
        calls.append(model)
        assert options["timeout"] == 90
        raise litellm.Timeout(
            "provider timeout detail must not be logged", model=model, llm_provider="gemini"
        )

    monkeypatch.setattr(gateway, "logger", FakeLogger())
    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)

    with pytest.raises(gateway.LLMTimeout):
        await gateway.complete(
            [{"role": "user", "content": "synthetic test prompt"}],
            "tutor",
            settings=settings,
            request_timeout_seconds=90,
        )

    failure = next(fields for event, fields in events if event == "llm_call_failed")
    assert calls == ["gemini/a"]
    assert failure["timeout_layer"] == "litellm_or_provider"
    assert failure["applied_timeout_seconds"] == 90
    assert failure["model_response_received"] is False
    assert failure["error_class"] == "Timeout"
    assert "provider timeout detail" not in repr(events)


@pytest.mark.anyio
async def test_tutor_timeout_remains_unchanged_without_quiz_override(monkeypatch):
    settings = _two_cloud_models(
        llm_timeout_seconds=40,
        llm_total_timeout_seconds=140,
    )
    captured = {}
    real_timeout = asyncio.timeout

    def recording_timeout(seconds):
        captured["gateway_timeout"] = seconds
        return real_timeout(seconds)

    async def acompletion(model, messages, **options):
        captured.update(
            model=model,
            litellm_timeout=options["timeout"],
            max_retries=options["max_retries"],
        )
        return _response("tutor mock answer")

    monkeypatch.setattr(gateway.asyncio, "timeout", recording_timeout)
    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    result = await gateway.complete(
        [{"role": "user", "content": "synthetic"}], "tutor", settings=settings
    )

    assert result.text == "tutor mock answer"
    assert captured == {
        "gateway_timeout": 40,
        "model": "gemini/a",
        "litellm_timeout": 40,
        "max_retries": 0,
    }


@pytest.mark.anyio
async def test_empty_structured_response_is_returned_without_fallback(monkeypatch):
    settings = Settings(
        _env_file=None,
        llm_tutor_model="gemini/gemini-3.5-flash",
        llm_api_key="test-only",
        llm_fallback_models=["gemini/gemini-3.5-flash-lite"],
    )
    calls = []

    async def acompletion(model, messages, **options):
        calls.append(model)
        response = _response("")
        response.choices[0].finish_reason = "stop"
        return response

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    result = await gateway.complete(
        [{"role": "user", "content": "synthetic"}],
        "tutor",
        settings=settings,
        response_format={"type": "json_object"},
    )

    assert result.text == ""
    assert result.finish_reason == "stop"
    assert calls == ["gemini/gemini-3.5-flash"]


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
        (httpx.ConnectError("secret prompt text"), gateway.LLMError, None),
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
        raise httpx.ConnectError("offline") if model == "gemini/a" else _rate_limit()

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
    settings = Settings(
        _env_file=None, llm_tutor_model="gemini/a", llm_api_key=None, llm_fallback_models=[]
    )
    with pytest.raises(gateway.LLMError):
        await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)


def _chained(outer: Exception, *inner: Exception) -> Exception:
    """Build the wrapper chain LiteLLM produces, innermost cause last."""
    current = outer
    for cause in inner:
        current.__cause__ = cause
        current = cause
    return outer


def _litellm_error(cls, status=None):
    return cls("boom", llm_provider="gemini", model="m")


@pytest.mark.parametrize(
    "exc",
    [
        httpx.ConnectError("refused"),
        httpx.ConnectTimeout("no route"),
        ConnectionRefusedError(),
        _chained(_litellm_error(litellm.APIConnectionError), httpx.ConnectError("refused")),
        # The OpenAI path reports a connection that never opened as a 500.
        _chained(_litellm_error(litellm.InternalServerError), httpx.ConnectError("refused")),
        _chained(_litellm_error(litellm.Timeout), httpx.ConnectTimeout("no route")),
        _litellm_error(litellm.AuthenticationError),
        _litellm_error(litellm.NotFoundError),
    ],
)
def test_failures_known_to_have_produced_no_answer(exc):
    assert type(gateway._classify(exc)) is gateway.LLMError


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (ConnectionError("reset"), gateway.LLMOutcomeUnknown),
        (ConnectionResetError(), gateway.LLMOutcomeUnknown),
        (httpx.ReadError("dropped"), gateway.LLMOutcomeUnknown),
        (httpx.RemoteProtocolError("dropped"), gateway.LLMOutcomeUnknown),
        (_chained(_litellm_error(litellm.APIConnectionError), httpx.ReadError("dropped")),
         gateway.LLMOutcomeUnknown),
        (_litellm_error(litellm.InternalServerError), gateway.LLMOutcomeUnknown),
        (_litellm_error(litellm.BadGatewayError), gateway.LLMOutcomeUnknown),
        (_litellm_error(litellm.ServiceUnavailableError), gateway.LLMOutcomeUnknown),
        (ValueError("a type nobody planned for"), gateway.LLMOutcomeUnknown),
        (TimeoutError(), gateway.LLMTimeout),
        (_chained(_litellm_error(litellm.Timeout), httpx.ReadTimeout("slow")), gateway.LLMTimeout),
    ],
)
def test_failures_that_may_have_produced_an_answer(exc, expected):
    assert type(gateway._classify(exc)) is expected


def _two_cloud_models(**overrides):
    return Settings(
        _env_file=None,
        llm_tutor_model="gemini/a",
        llm_api_key="key",
        llm_fallback_models=["gemini/b"],
        **overrides,
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (httpx.ReadError("dropped after sending"), gateway.LLMOutcomeUnknown),
        (ConnectionError("reset"), gateway.LLMOutcomeUnknown),
        (_litellm_error(litellm.ServiceUnavailableError), gateway.LLMOutcomeUnknown),
        (TimeoutError(), gateway.LLMTimeout),
    ],
)
async def test_unknown_result_stops_retries_and_fallback(monkeypatch, raised, expected):
    calls = []

    async def acompletion(model, **_kwargs):
        calls.append(model)
        raise raised

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    with pytest.raises(expected):
        await gateway.complete(
            [{"role": "user", "content": "x"}], "tutor", settings=_two_cloud_models()
        )
    assert calls == ["gemini/a"]


@pytest.mark.anyio
async def test_hanging_model_stops_at_our_own_deadline_without_a_fallback(monkeypatch):
    calls = []

    async def acompletion(model, **_kwargs):
        calls.append(model)
        await asyncio.sleep(30)

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    with pytest.raises(gateway.LLMTimeout):
        await gateway.complete(
            [{"role": "user", "content": "x"}],
            "tutor",
            settings=_two_cloud_models(llm_timeout_seconds=0.1),
        )
    assert calls == ["gemini/a"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "raised",
    [httpx.ConnectError("refused"), _rate_limit()],
)
async def test_certain_failure_still_falls_back_to_the_next_model(monkeypatch, raised):
    calls = []

    async def acompletion(model, **_kwargs):
        calls.append(model)
        if model == "gemini/a":
            raise raised
        return _response("cevap [1]")

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    result = await gateway.complete(
        [{"role": "user", "content": "x"}], "tutor", settings=_two_cloud_models()
    )
    assert calls == ["gemini/a", "gemini/b"] and result.model == "gemini/b"


@pytest.mark.anyio
async def test_spent_budget_after_certain_failures_stays_retryable(monkeypatch):
    calls = []

    async def acompletion(model, **_kwargs):
        calls.append(model)
        await asyncio.sleep(1.1)
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    with pytest.raises(gateway.LLMError) as caught:
        await gateway.complete(
            [{"role": "user", "content": "x"}],
            "tutor",
            settings=_two_cloud_models(llm_total_timeout_seconds=1.5),
        )
    assert calls == ["gemini/a"] and type(caught.value) is gateway.LLMError


@pytest.mark.anyio
async def test_stream_broken_before_the_first_token_stops_on_unknown_result(monkeypatch):
    calls = []

    async def acompletion(model, **_kwargs):
        calls.append(model)
        raise httpx.ReadError("dropped")

    monkeypatch.setattr(gateway.litellm, "acompletion", acompletion)
    with pytest.raises(gateway.LLMOutcomeUnknown):
        async for _ in gateway.stream(
            [{"role": "user", "content": "x"}], "tutor", settings=_two_cloud_models()
        ):
            pass
    assert calls == ["gemini/a"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (httpx.ReadError("dropped"), gateway.LLMError),
        (TimeoutError(), gateway.LLMTimeout),
        (_rate_limit(), gateway.LLMRateLimited),
    ],
)
async def test_embedding_failures(monkeypatch, raised, expected):
    async def aembedding(**_kwargs):
        raise raised

    monkeypatch.setattr(gateway.litellm, "aembedding", aembedding)
    with pytest.raises(gateway.LLMError) as caught:
        await gateway.embed(["x"], settings=Settings(_env_file=None))
    assert type(caught.value) is expected


class _Provider:
    """A real socket that reads the whole request, counts it and drops the connection."""

    def __init__(self, response_status: int | None = None):
        self.requests = 0
        self.response_status = response_status

    async def _handle(self, reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        length = next(
            (
                int(line.split(b":")[1])
                for line in head.split(b"\r\n")
                if line.lower().startswith(b"content-length:")
            ),
            0,
        )
        await reader.readexactly(length)
        self.requests += 1
        if self.response_status is not None:
            body = b'{"error":{"message":"temporarily unavailable"}}'
            writer.write(
                f"HTTP/1.1 {self.response_status} Service Unavailable\r\n"
                f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n"
                "Connection: close\r\n\r\n".encode()
                + body
            )
            await writer.drain()
        writer.close()

    async def __aenter__(self):
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        return f"http://127.0.0.1:{self._server.sockets[0].getsockname()[1]}"

    async def __aexit__(self, *_exc):
        self._server.close()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "models",
    # openai/ matters most: its SDK resends on a dropped connection unless told not to.
    [("openai/a", "openai/b"), ("gemini/a", "gemini/b")],
)
async def test_connection_dropped_after_the_provider_got_the_request_is_not_resent(models):
    provider = _Provider()
    async with provider as base:
        settings = Settings(
            _env_file=None,
            llm_tutor_model=models[0],
            llm_fallback_models=[models[1]],
            llm_api_key="fake",
            llm_api_base=base,
            llm_reasoning_effort=None,
        )
        with pytest.raises(gateway.LLMOutcomeUnknown):
            await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)
    assert provider.requests == 1


@pytest.mark.anyio
async def test_gemini_503_is_not_retried_by_litellm_or_fallen_back():
    provider = _Provider(response_status=503)
    async with provider as base:
        settings = Settings(
            _env_file=None,
            llm_tutor_model="gemini/a",
            llm_fallback_models=["gemini/b"],
            llm_api_key="fake",
            llm_api_base=base,
            llm_reasoning_effort=None,
        )
        with pytest.raises(gateway.LLMOutcomeUnknown):
            await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)
    assert provider.requests == 1


@pytest.mark.anyio
async def test_refused_connection_never_reached_a_provider_and_falls_back(monkeypatch):
    # Bind a port and release it, so nothing listens there.
    server = await asyncio.start_server(lambda *_: None, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()

    real = gateway.litellm.acompletion
    calls = []

    async def spy(model, **kwargs):
        calls.append(model)
        return await real(model=model, **kwargs)

    monkeypatch.setattr(gateway.litellm, "acompletion", spy)
    settings = Settings(
        _env_file=None,
        llm_tutor_model="openai/a",
        llm_fallback_models=["openai/b"],
        llm_api_key="fake",
        llm_api_base=f"http://127.0.0.1:{port}",
        llm_reasoning_effort=None,
    )
    with pytest.raises(gateway.LLMError) as caught:
        await gateway.complete([{"role": "user", "content": "x"}], "tutor", settings=settings)
    assert type(caught.value) is gateway.LLMError
    assert calls == ["openai/a", "openai/b"]

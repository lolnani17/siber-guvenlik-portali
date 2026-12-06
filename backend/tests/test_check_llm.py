"""The key check reports a status per model and never the key or the provider's message."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import httpx
import litellm
import pytest

from app.core.config import Settings

SECRET = "AIzaSy-test-secret-key-0123456789"


def _load():
    path = Path(__file__).resolve().parents[1] / "scripts" / "check_llm.py"
    spec = importlib.util.spec_from_file_location("check_llm", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = _load()


def _error(cls):
    # Provider messages can carry the request URL, and with it the key.
    return cls(f"error at https://x/?key={SECRET}", llm_provider="gemini", model="m")


@pytest.mark.parametrize(
    ("exc", "status"),
    [
        (_error(litellm.AuthenticationError), "invalid_key"),
        (_error(litellm.BadRequestError), "invalid_key"),
        (_error(litellm.RateLimitError), "quota"),
        (_error(litellm.NotFoundError), "model_missing"),
        (_error(litellm.ServiceUnavailableError), "unreachable"),
        (httpx.ConnectError("refused"), "unreachable"),
        (TimeoutError(), "timeout"),
        (ValueError("?"), "unknown"),
    ],
)
def test_errors_become_status_words(exc, status):
    assert check.classify(exc) == status


def _settings(**overrides):
    values = {
        "llm_tutor_model": "gemini/a",
        "llm_fallback_models": ["gemini/b", "ollama_chat/c"],
        "llm_api_key": SECRET,
        **overrides,
    }
    return Settings(_env_file=None, **values)


@pytest.mark.anyio
async def test_each_model_and_the_embedding_get_a_status(monkeypatch):
    async def acompletion(model, **options):
        assert options["max_tokens"] == 16 and "reasoning_effort" not in options
        if model == "gemini/b":
            raise _error(litellm.RateLimitError)
        if model == "ollama_chat/c":
            raise httpx.ConnectError("refused")
        return SimpleNamespace()

    async def embed(texts, settings=None):
        return [[0.0]]

    monkeypatch.setattr(litellm, "acompletion", acompletion)
    monkeypatch.setattr("app.llm.gateway.embed", embed)
    rows, primary_ok = await check.run(_settings())
    assert [(r[1], r[2]) for r in rows] == [
        ("gemini/a", "ok"), ("gemini/b", "quota"), ("ollama_chat/c", "unreachable"),
        (_settings().embedding_model, "ok"),
    ]
    assert primary_ok


@pytest.mark.anyio
async def test_a_cloud_model_without_a_key_is_reported_not_called(monkeypatch):
    calls = []

    async def acompletion(model, **_options):
        calls.append(model)
        return SimpleNamespace()

    async def embed(texts, settings=None):
        return [[0.0]]

    monkeypatch.setattr(litellm, "acompletion", acompletion)
    monkeypatch.setattr("app.llm.gateway.embed", embed)
    rows, primary_ok = await check.run(_settings(llm_api_key=None))
    assert rows[0][2] == "no_key" and not primary_ok
    assert calls == ["ollama_chat/c"]


def test_output_never_contains_the_key(tmp_path, monkeypatch, capsys):
    env = tmp_path / "demo.env"
    env.write_text(f"LLM_API_KEY={SECRET}\nLLM_TUTOR_MODEL=gemini/a\nLLM_FALLBACK_MODELS=[]\n")

    async def acompletion(model, **_options):
        raise _error(litellm.AuthenticationError)

    async def embed(texts, settings=None):
        return [[0.0]]

    monkeypatch.setattr(litellm, "acompletion", acompletion)
    monkeypatch.setattr("app.llm.gateway.embed", embed)
    monkeypatch.setattr("sys.argv", ["check_llm.py", "--env-file", str(env)])
    monkeypatch.delenv("PORTAL_ENV_FILE", raising=False)
    # Settings reads PORTAL_ENV_FILE at import; this process imported it already, so read the
    # file through Settings' own argument instead and check the printed lines.
    monkeypatch.setattr("app.core.config.Settings.model_config", {**Settings.model_config, "env_file": str(env)})
    assert check.main() == 1
    out = capsys.readouterr()
    assert SECRET not in out.out and SECRET not in out.err
    assert "anahtar geçersiz" in out.out and "LLM_API_KEY: ayarlı" in out.out


def test_missing_env_file_is_reported(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["check_llm.py", "--env-file", str(tmp_path / "absent")])
    assert check.main() == 2

"""A question whose result upstream is unknown must never reach a model a second time.

Runs the real tutor_api, RagTutorProvider and gateway; only the model call and retrieval are
replaced, so the counts below are real calls the gateway would have made.
"""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest

from app.content.service import RetrievedChunk
from app.core.config import Settings
from app.llm import gateway
from app.tutor import service as tutor_service
from app.tutor.provider import RagTutorProvider
from app.tutor_api.schemas import MessageCreate, TutorMode
from app.tutor_api.service import TutorProviderFailure, send_message
from tests.test_tutor_api import tutor_db, tutor_scenario  # noqa: F401  (pytest fixtures)


def _answer(text="Firewall trafiği filtreler [1]."):
    message = SimpleNamespace(content=text)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=None)


class Model:
    """Stands in for litellm.acompletion: plays a script and records every call."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls: list[str] = []

    async def __call__(self, model, **_kwargs):
        self.calls.append(model)
        step = self.script.pop(0)
        if callable(step):
            step = await step()
        if isinstance(step, Exception):
            raise step
        return _answer(step)


@asynccontextmanager
async def _unused_session():
    yield None


@pytest.fixture
def rag(monkeypatch):
    chunk = RetrievedChunk(
        chunk_id=uuid4(), document_id=uuid4(), title="Ders Notu", page_start=3, page_end=3,
        content="Firewall trafiği filtreler.", similarity=0.9, score=0.1,
    )

    async def retrieve_sources(*_args, **_kwargs):
        return [chunk]

    monkeypatch.setattr(tutor_service, "retrieve_sources", retrieve_sources)
    settings = Settings(
        _env_file=None, llm_tutor_model="gemini/a", llm_fallback_models=["gemini/b"],
        llm_api_key="fake",
    )

    def build(*script):
        model = Model(*script)
        monkeypatch.setattr(gateway.litellm, "acompletion", model)
        return model, RagTutorProvider(_unused_session, settings)

    return build


def _conversation(client, scenario):
    created = client.post(
        "/api/v1/tutor/conversations", json={"course_id": str(scenario.course_id)}
    ).json()
    return f"/api/v1/tutor/conversations/{created['id']}/messages"


def _body():
    return {"client_request_id": str(uuid4()), "mode": "answer_question", "content": "Firewall nedir?"}


def _gemini_503():
    return gateway.litellm.ServiceUnavailableError(
        "temporarily unavailable", llm_provider="gemini", model="gemini/a"
    )


def _assistant(client, path):
    return next(m for m in client.get(path).json()["items"] if m["role"] == "assistant")


@pytest.mark.parametrize(
    "failure",
    [httpx.ReadError("dropped after the provider got it"), _gemini_503()],
)
def test_unknown_outcome_is_terminal_and_the_same_id_never_regenerates(
    tutor_scenario, rag, failure
):  # noqa: F811
    model, provider = rag(failure)
    with tutor_scenario.as_user(provider=provider) as client:
        path = _conversation(client, tutor_scenario)
        body = _body()
        first = client.post(path, json=body)
        stored = _assistant(client, path)
        replay = client.post(path, json=body)

    assert first.status_code == 502 and first.json()["code"] == "tutor_provider_error"
    assert (stored["status"], stored["error_code"], stored["retryable"]) == ("failed", "provider_error", False)
    # 200 terminal replay of the same failure: no retry, and no fallback to gemini/b.
    assert replay.status_code == 200
    message = replay.json()["assistant_message"]
    assert (message["id"], message["status"], message["retryable"]) == (stored["id"], "failed", False)
    assert model.calls == ["gemini/a"]


def test_timeout_is_terminal_and_the_same_id_never_regenerates(tutor_scenario, rag):  # noqa: F811
    model, provider = rag(TimeoutError())
    with tutor_scenario.as_user(provider=provider) as client:
        path = _conversation(client, tutor_scenario)
        body = _body()
        first = client.post(path, json=body)
        replay = client.post(path, json=body)

    assert first.status_code == 504 and first.json()["code"] == "tutor_provider_timeout"
    assert replay.status_code == 200 and replay.json()["assistant_message"]["retryable"] is False
    assert model.calls == ["gemini/a"]


def test_the_student_may_still_ask_again_with_a_new_id(tutor_scenario, rag):  # noqa: F811
    model, provider = rag(httpx.ReadError("dropped"), "Firewall trafiği filtreler [1].")
    with tutor_scenario.as_user(provider=provider) as client:
        path = _conversation(client, tutor_scenario)
        assert client.post(path, json=_body()).status_code == 502
        again = client.post(path, json=_body())

    assert again.status_code == 201
    assert again.json()["assistant_message"]["source_found"] is True
    assert len(model.calls) == 2


def test_certain_failure_stays_retryable_with_the_same_id(tutor_scenario, rag):  # noqa: F811
    refused = httpx.ConnectError("connection refused")
    model, provider = rag(refused, refused, "Firewall trafiği filtreler [1].")
    with tutor_scenario.as_user(provider=provider) as client:
        path = _conversation(client, tutor_scenario)
        body = _body()
        first = client.post(path, json=body)
        stored = _assistant(client, path)
        retry = client.post(path, json=body)

    assert first.status_code == 503 and first.json()["code"] == "tutor_provider_unavailable"
    assert stored["retryable"] is True
    assert model.calls == ["gemini/a", "gemini/b", "gemini/a"]
    assert retry.status_code == 201
    assert retry.json()["assistant_message"]["id"] == stored["id"]


def test_certain_failure_falls_back_within_one_request(tutor_scenario, rag):  # noqa: F811
    model, provider = rag(httpx.ConnectError("refused"), "Firewall trafiği filtreler [1].")
    with tutor_scenario.as_user(provider=provider) as client:
        response = client.post(_conversation(client, tutor_scenario), json=_body())

    assert response.status_code == 201 and response.json()["assistant_message"]["source_found"] is True
    assert model.calls == ["gemini/a", "gemini/b"]


def test_rate_limit_keeps_retry_after_and_stays_retryable(tutor_scenario, rag):  # noqa: F811
    from tests.test_llm_gateway import _rate_limit

    model, provider = rag(_rate_limit({"retry-after": "12"}), _rate_limit({"retry-after": "12"}))
    with tutor_scenario.as_user(provider=provider) as client:
        path = _conversation(client, tutor_scenario)
        first = client.post(path, json=_body())
        stored = _assistant(client, path)

    assert first.status_code == 503 and first.json()["code"] == "tutor_provider_rate_limited"
    assert first.headers["Retry-After"] == "12"
    assert stored["retryable"] is True


def test_successful_answer_replays_without_regenerating(tutor_scenario, rag):  # noqa: F811
    model, provider = rag("Firewall trafiği filtreler [1].")
    with tutor_scenario.as_user(provider=provider) as client:
        path = _conversation(client, tutor_scenario)
        body = _body()
        first = client.post(path, json=body)
        replay = client.post(path, json=body)

    assert (first.status_code, replay.status_code) == (201, 200)
    assert replay.json()["assistant_message"]["id"] == first.json()["assistant_message"]["id"]
    assert model.calls == ["gemini/a"]


def test_pending_duplicate_then_dropped_connection_makes_one_call(tutor_scenario, rag):  # noqa: F811
    """202 while the first send runs; once it drops, the same ID replays a terminal failure."""
    entered, release = asyncio.Event(), asyncio.Event()

    async def blocked_then_dropped():
        entered.set()
        await release.wait()
        return httpx.ReadError("dropped")

    model, provider = rag(blocked_then_dropped)

    with tutor_scenario.as_user() as client:
        created = client.post(
            "/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}
        ).json()
    payload = MessageCreate(
        client_request_id=uuid4(), mode=TutorMode.ANSWER_QUESTION, content="Firewall nedir?"
    )

    async def submit():
        async with tutor_scenario.db.sessions() as session:
            return await send_message(
                session, user_id=tutor_scenario.user_id, conversation_id=UUID(created["id"]),
                payload=payload, provider=provider, max_content_chars=4000, history_limit=20,
                rate_per_minute=100, rate_per_day=1000, timeout_seconds=5,
                pending_lease_seconds=90, max_context_chars=20_000,
            )

    async def exercise():
        first = asyncio.create_task(submit())
        await asyncio.wait_for(entered.wait(), timeout=5)
        during = await submit()  # the concurrent duplicate: pending, no second call
        release.set()
        with pytest.raises(TutorProviderFailure):
            await first
        after = await submit()
        return during, after

    during, after = asyncio.run(exercise())
    _, assistant, replay, pending = during
    assert pending is True and replay is False and assistant.status == "pending"
    _, assistant, replay, pending = after
    assert replay is True and pending is False
    assert (assistant.status, assistant.retryable) == ("failed", False)
    assert model.calls == ["gemini/a"]

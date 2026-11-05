import asyncio
import os
from contextlib import contextmanager
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.courses.models import Course, Enrollment
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.main import app
from app.tutor_api.models import TutorConversation, TutorMessage
from app.tutor_api.ports import TutorGenerationResult
from app.tutor_api.schemas import MessageCreate, TutorMode
from app.tutor_api.service import send_message
from app.users.models import User

TEST_URL = os.getenv("COURSE_TEST_DATABASE_URL")
if not TEST_URL:
    pytestmark = pytest.mark.skip(reason="Set COURSE_TEST_DATABASE_URL to isolated PostgreSQL.")


@pytest.fixture(scope="module")
def tutor_db():
    if not TEST_URL:
        pytest.skip("COURSE_TEST_DATABASE_URL is required")
    parsed = urlsplit(TEST_URL)
    database = unquote(parsed.path.lstrip("/")).lower()
    if "test" not in database or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("Tutor tests require a loopback PostgreSQL database with 'test' in its name")
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async def verify():
        async with engine.connect() as conn:
            actual = (await conn.exec_driver_sql("select current_database()")).scalar_one()
            assert actual == database
    asyncio.run(verify())
    yield SimpleNamespace(engine=engine, sessions=sessions)
    asyncio.run(engine.dispose())


@pytest.fixture
def tutor_scenario(tutor_db):
    suffix = uuid4().hex
    user_id, other_id = uuid4(), uuid4()
    course_id = uuid4()
    student_sub, other_sub = f"tutor-student-{suffix}", f"tutor-other-{suffix}"
    async def seed():
        async with tutor_db.sessions() as s, s.begin():
            s.add_all([
                User(id=user_id, keycloak_sub=student_sub, display_name="Tutor student"),
                User(id=other_id, keycloak_sub=other_sub, display_name="Other student"),
                Course(id=course_id, code=f"TUT-{suffix[:8]}", term="2026-Fall",
                       title="Tutor test course", owner_user_id=user_id),
                Enrollment(user_id=user_id, course_id=course_id),
            ])
    asyncio.run(seed())
    identity = CurrentUser(sub=student_sub, roles=frozenset({"student"}))
    @contextmanager
    def as_user(who=identity, provider=None):
        prev = app.dependency_overrides.copy()
        async def db_override():
            async with tutor_db.sessions() as s:
                yield s
        app.dependency_overrides[get_db_session] = db_override
        app.dependency_overrides[current_user] = lambda: who
        if provider is not None:
            app.dependency_overrides[get_provider_dependency()] = lambda: provider
        app.dependency_overrides[get_settings] = lambda: Settings(
            tutor_provider_mode="unconfigured", app_env="test", tutor_rate_per_minute=100,
            tutor_rate_per_day=1000)
        try:
            with TestClient(app) as client:
                yield client
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(prev)
    yield SimpleNamespace(user_id=user_id, other_id=other_id, course_id=course_id,
                          identity=identity, other=CurrentUser(sub=other_sub, roles=frozenset({"student"})),
                          as_user=as_user, db=tutor_db)
    async def cleanup():
        async with tutor_db.sessions() as s, s.begin():
            await s.execute(delete(TutorConversation).where(TutorConversation.id.in_(
                select(TutorConversation.id).where(TutorConversation.user_id.in_([user_id, other_id])))))
            await s.execute(delete(Enrollment).where(Enrollment.course_id == course_id))
            await s.execute(delete(Course).where(Course.id == course_id))
            await s.execute(delete(User).where(User.id.in_([user_id, other_id])))
    from sqlalchemy import select
    asyncio.run(cleanup())


def get_provider_dependency():
    from app.tutor_api.router import get_tutor_provider
    return get_tutor_provider


class FakeProvider:
    def __init__(self, fail=None):
        self.calls = 0
        self.fail = fail
    async def generate(self, request):
        self.calls += 1
        if self.fail:
            raise self.fail
        return TutorGenerationResult(answer="A test explanation", source_found=False)


def test_student_creates_private_conversation_and_other_user_gets_404(tutor_scenario):
    with tutor_scenario.as_user() as client:
        created = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)})
    assert created.status_code == 201
    conversation_id = created.json()["id"]
    with tutor_scenario.as_user(tutor_scenario.other) as client:
        denied = client.get(f"/api/v1/tutor/conversations/{conversation_id}")
    assert denied.status_code == 404


def test_message_idempotency_and_mock_marker(tutor_scenario):
    provider = FakeProvider()
    with tutor_scenario.as_user(provider=provider) as client:
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
        payload = {"client_request_id": str(uuid4()), "mode": "answer_question", "content": "What is MFA?"}
        first = client.post(f"/api/v1/tutor/conversations/{conversation['id']}/messages", json=payload)
        second = client.post(f"/api/v1/tutor/conversations/{conversation['id']}/messages", json=payload)
    assert first.status_code == 201
    assert second.status_code == 200
    assert provider.calls == 1
    assert second.json()["assistant_message"]["content"] == "A test explanation"
    assert second.json()["assistant_message"]["source_found"] is False


def test_reused_request_id_with_different_content_returns_409(tutor_scenario):
    provider = FakeProvider()
    request_id = str(uuid4())
    with tutor_scenario.as_user(provider=provider) as client:
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
        path = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
        first = client.post(path, json={"client_request_id": request_id,
            "mode": "answer_question", "content": "First payload"})
        second = client.post(path, json={"client_request_id": request_id,
            "mode": "answer_question", "content": "Different payload"})
    assert first.status_code == 201
    assert second.status_code == 409
    assert provider.calls == 1


def test_unconfigured_provider_returns_503(tutor_scenario):
    with tutor_scenario.as_user() as client:
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
        response = client.post(f"/api/v1/tutor/conversations/{conversation['id']}/messages", json={
            "client_request_id": str(uuid4()), "mode": "explain_topic", "content": "Explain TLS"
        })
    assert response.status_code == 503


def test_explicit_local_mock_is_visibly_marked(tutor_scenario):
    with tutor_scenario.as_user() as client:
        app.dependency_overrides[get_settings] = lambda: Settings(
            app_env="local", tutor_provider_mode="mock", tutor_rate_per_minute=100,
            tutor_rate_per_day=1000)
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
        response = client.post(f"/api/v1/tutor/conversations/{conversation['id']}/messages", json={
            "client_request_id": str(uuid4()), "mode": "explain_topic", "content": "Explain DNS"
        })
    assert response.status_code == 201
    answer = response.json()["assistant_message"]
    assert answer["is_mock"] is True
    assert "gerçek AI çıktısı değildir" in answer["content"]


def test_provider_rate_limit_persists_safe_failure_and_retry_after(tutor_scenario):
    from app.tutor_api.ports import TutorProviderRateLimited
    provider = FakeProvider(TutorProviderRateLimited(25))
    with tutor_scenario.as_user(provider=provider) as client:
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
        response = client.post(f"/api/v1/tutor/conversations/{conversation['id']}/messages", json={
            "client_request_id": str(uuid4()), "mode": "practice_question", "content": "Ask me a question"
        })
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "25"


def test_provider_timeout_returns_504(tutor_scenario):
    class SlowProvider:
        async def generate(self, request):
            await asyncio.sleep(0.05)
            return TutorGenerationResult(answer="late", source_found=False)
    with tutor_scenario.as_user(provider=SlowProvider()) as client:
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
        # Override only the timeout for this call through Settings dependency.
        app.dependency_overrides[get_settings] = lambda: Settings(
            tutor_provider_mode="unconfigured", app_env="test", tutor_provider_timeout_seconds=0.005,
            tutor_rate_per_minute=100, tutor_rate_per_day=1000)
        response = client.post(f"/api/v1/tutor/conversations/{conversation['id']}/messages", json={
            "client_request_id": str(uuid4()), "mode": "explain_topic", "content": "Explain DNS"
        })
    assert response.status_code == 504


def test_user_quota_returns_retry_after(tutor_scenario):
    provider = FakeProvider()
    with tutor_scenario.as_user(provider=provider) as client:
        app.dependency_overrides[get_settings] = lambda: Settings(
            tutor_provider_mode="unconfigured", app_env="test", tutor_rate_per_minute=1,
            tutor_rate_per_day=1000)
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
        path = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
        first = client.post(path, json={"client_request_id": str(uuid4()),
            "mode": "answer_question", "content": "First question"})
        second = client.post(path, json={"client_request_id": str(uuid4()),
            "mode": "answer_question", "content": "Second question"})
    assert first.status_code == 201
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) >= 1


def test_teacher_cannot_use_student_tutor_routes_or_unenrolled_course(tutor_scenario):
    teacher = CurrentUser(sub=tutor_scenario.identity.sub, roles=frozenset({"teacher"}))
    with tutor_scenario.as_user(teacher) as client:
        forbidden = client.get("/api/v1/tutor/conversations")
        inaccessible = client.post("/api/v1/tutor/conversations", json={"course_id": str(uuid4())})
    assert forbidden.status_code == 403
    assert inaccessible.status_code == 403


def test_student_cannot_open_course_without_active_enrollment(tutor_scenario):
    with tutor_scenario.as_user() as client:
        response = client.post("/api/v1/tutor/conversations", json={"course_id": str(uuid4())})
    assert response.status_code == 404


def test_missing_token_returns_401():
    from app.auth.deps import current_user as auth_dependency
    previous = app.dependency_overrides.copy()
    app.dependency_overrides.pop(auth_dependency, None)
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/tutor/conversations")
        assert response.status_code == 401
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_admin_role_is_not_enabled_for_tutor_in_this_milestone(tutor_scenario):
    admin = CurrentUser(sub=tutor_scenario.identity.sub, roles=frozenset({"admin"}))
    with tutor_scenario.as_user(admin) as client:
        response = client.get("/api/v1/tutor/conversations")
    assert response.status_code == 403


def test_invalid_course_uuid_returns_422(tutor_scenario):
    with tutor_scenario.as_user() as client:
        response = client.post("/api/v1/tutor/conversations", json={"course_id": "not-a-uuid"})
    assert response.status_code == 422


def test_unknown_request_fields_are_rejected(tutor_scenario):
    with tutor_scenario.as_user() as client:
        response = client.post("/api/v1/tutor/conversations", json={
            "course_id": str(tutor_scenario.course_id), "user_id": str(tutor_scenario.other_id),
            "role": "admin"})
    assert response.status_code == 422


def test_retryable_provider_failure_reuses_same_rows(tutor_scenario):
    from app.tutor_api.ports import TutorProviderUnavailable
    class OnceUnavailable:
        def __init__(self): self.calls = 0
        async def generate(self, request):
            self.calls += 1
            if self.calls == 1:
                raise TutorProviderUnavailable
            return TutorGenerationResult(answer="Recovered", source_found=False)
    provider = OnceUnavailable()
    request_id = str(uuid4())
    with tutor_scenario.as_user(provider=provider) as client:
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
        path = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
        body = {"client_request_id": request_id, "mode": "answer_question", "content": "Retry safely"}
        first = client.post(path, json=body)
        failed_history = client.get(path).json()["items"]
        second = client.post(path, json=body)
    assert first.status_code == 503
    assert first.json()["code"] == "tutor_provider_unavailable"
    failed_assistant = next(item for item in failed_history if item["role"] == "assistant")
    assert failed_assistant["retryable"] is True
    assert second.status_code == 201
    assert provider.calls == 2
    assert second.json()["assistant_message"]["content"] == "Recovered"


def test_sending_to_missing_conversation_returns_resource_not_found(tutor_scenario):
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        response = client.post(
            f"/api/v1/tutor/conversations/{uuid4()}/messages",
            json={"client_request_id": str(uuid4()), "mode": "answer_question", "content": "Question"},
        )

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "resource_not_found"


def test_concurrent_idempotent_requests_call_provider_once(tutor_scenario):
    class BlockingProvider:
        def __init__(self):
            self.calls = 0
            self.entered = asyncio.Event()
            self.release = asyncio.Event()
        async def generate(self, request):
            self.calls += 1
            self.entered.set()
            await self.release.wait()
            return TutorGenerationResult(answer="One response", source_found=False)

    with tutor_scenario.as_user() as client:
        conversation = client.post("/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}).json()
    provider = BlockingProvider()
    payload = MessageCreate(client_request_id=uuid4(), mode=TutorMode.ANSWER_QUESTION, content="Concurrency")

    async def exercise():
        async def submit():
            async with tutor_scenario.db.sessions() as session:
                return await send_message(session, user_id=tutor_scenario.user_id,
                    conversation_id=UUID(conversation["id"]), payload=payload, provider=provider,
                    max_content_chars=4000, history_limit=20, rate_per_minute=100,
                    rate_per_day=1000, timeout_seconds=5, pending_lease_seconds=90,
                    max_context_chars=20_000)
        first_task = asyncio.create_task(submit())
        # Wait until the first request is inside the provider (not until it finishes: it is
        # blocked there, and waiting the full provider timeout made the test race it).
        entered = asyncio.create_task(provider.entered.wait())
        await asyncio.wait({first_task, entered}, timeout=5, return_when=asyncio.FIRST_COMPLETED)
        entered.cancel()
        if first_task.done():
            first_task.result()
        assert provider.entered.is_set(), "first request did not reach provider"
        second_task = asyncio.create_task(submit())
        await asyncio.sleep(0.05)
        provider.release.set()
        first, second = await asyncio.gather(first_task, second_task)
        return first, second

    first, second = asyncio.run(exercise())
    assert provider.calls == 1
    assert first[0].id == second[0].id
    assert first[1].id == second[1].id
    assert first[3] is False and (second[2] is True or second[3] is True)


def test_concurrent_requests_cannot_exceed_user_quota(tutor_scenario):
    provider = FakeProvider()
    with tutor_scenario.as_user() as client:
        conversation_ids = [client.post("/api/v1/tutor/conversations", json={
            "course_id": str(tutor_scenario.course_id)}).json()["id"] for _ in range(2)]

    async def exercise():
        async def submit(conversation_id):
            async with tutor_scenario.db.sessions() as session:
                return await send_message(session, user_id=tutor_scenario.user_id,
                    conversation_id=UUID(conversation_id),
                    payload=MessageCreate(client_request_id=uuid4(), mode=TutorMode.ANSWER_QUESTION,
                                          content="Quota race"), provider=provider,
                    max_content_chars=4000, history_limit=20, rate_per_minute=1,
                    rate_per_day=1000, timeout_seconds=5, pending_lease_seconds=90,
                    max_context_chars=20_000)
        return await asyncio.gather(*(submit(cid) for cid in conversation_ids), return_exceptions=True)

    results = asyncio.run(exercise())
    assert sum(isinstance(result, tuple) for result in results) == 1
    assert sum(isinstance(result, Exception) for result in results) == 1
    assert provider.calls == 1


def test_http_202_and_pending_polling_contract(tutor_scenario, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from app.tutor_api import router as tutor_router

    async def claim_pending(session, *, user_id, conversation_id, payload, **_kwargs):
        conversation = await session.get(TutorConversation, conversation_id)
        user_message = TutorMessage(conversation_id=conversation_id,
            turn_index=conversation.next_turn_index, role="user", mode=payload.mode.value,
            content=payload.content, status="completed", client_request_id=payload.client_request_id,
            source_found=None, citations=[])
        assistant = TutorMessage(conversation_id=conversation_id,
            turn_index=conversation.next_turn_index, role="assistant", mode=payload.mode.value,
            content=None, status="pending", source_found=None, citations=[],
            generation_expires_at=datetime.now(UTC) + timedelta(seconds=60))
        conversation.next_turn_index += 1
        session.add_all([user_message, assistant])
        await session.commit()
        await session.refresh(user_message)
        await session.refresh(assistant)
        return user_message, assistant, False, True

    monkeypatch.setattr(tutor_router.service, "send_message", claim_pending)
    with tutor_scenario.as_user() as client:
        created = client.post("/api/v1/tutor/conversations", json={
            "course_id": str(tutor_scenario.course_id)})
        conversation_id = created.json()["id"]
        path = f"/api/v1/tutor/conversations/{conversation_id}/messages"
        response = client.post(path, json={"client_request_id": str(uuid4()),
            "mode": "answer_question", "content": "Polling contract"})
        polled = client.get(path)

    assert created.status_code == 201
    assert response.status_code == 202
    assert response.headers["Retry-After"] == "1"
    assert response.json()["status"] == "pending"
    assert response.json()["assistant_message_id"]
    assert polled.status_code == 200
    assert any(item["status"] == "pending" for item in polled.json()["items"])


def test_messages_are_ordered_by_turn_and_paginate_without_gaps(tutor_scenario):
    # A turn's user and assistant rows are written in one transaction and share created_at,
    # so the order must come from (turn_index, role), not from the random UUID.
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        conversation = client.post(
            "/api/v1/tutor/conversations", json={"course_id": str(tutor_scenario.course_id)}
        ).json()
        url = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
        for n in range(1, 4):
            sent = client.post(url, json={"client_request_id": str(uuid4()),
                                          "mode": "answer_question", "content": f"Soru {n}"})
            assert sent.status_code == 201
        full = client.get(url).json()["items"]
        first_page = client.get(url, params={"limit": 4}).json()
        second_page = client.get(
            url, params={"limit": 4, "before_id": first_page["next_before_id"]}
        ).json()

    expected = [(t, r) for t in (1, 2, 3) for r in ("user", "assistant")]
    assert [(m["turn_index"], m["role"]) for m in full] == expected
    assert [(m["turn_index"], m["role"]) for m in first_page["items"]] == expected[2:]
    assert first_page["next_before_id"] == first_page["items"][0]["id"]
    assert [(m["turn_index"], m["role"]) for m in second_page["items"]] == expected[:2]
    assert second_page["next_before_id"] is None


def test_provider_receives_history_oldest_first_with_questions_before_answers(tutor_scenario):
    class Recording:
        def __init__(self):
            self.histories = []
        async def generate(self, request):
            self.histories.append([(m.role, m.content) for m in request.history])
            return TutorGenerationResult(answer=f"Cevap {len(self.histories)}", source_found=False)

    provider = Recording()
    with tutor_scenario.as_user(provider=provider) as client:
        conversation = client.post("/api/v1/tutor/conversations",
                                   json={"course_id": str(tutor_scenario.course_id)}).json()
        url = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
        for n in (1, 2, 3):
            client.post(url, json={"client_request_id": str(uuid4()), "mode": "answer_question",
                                   "content": f"Soru {n}"})

    assert provider.histories[0] == []
    assert provider.histories[2] == [
        ("user", "Soru 1"), ("assistant", "Cevap 1"), ("user", "Soru 2"), ("assistant", "Cevap 2"),
    ]


def test_retryable_failure_stops_being_retryable_when_retries_run_out(tutor_scenario):
    from app.tutor_api.ports import TutorProviderUnavailable

    class AlwaysUnavailable:
        def __init__(self):
            self.calls = 0
        async def generate(self, request):
            self.calls += 1
            raise TutorProviderUnavailable

    provider = AlwaysUnavailable()
    body = {"client_request_id": str(uuid4()), "mode": "answer_question", "content": "Retry"}
    with tutor_scenario.as_user(provider=provider) as client:
        conversation = client.post("/api/v1/tutor/conversations",
                                   json={"course_id": str(tutor_scenario.course_id)}).json()
        url = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
        statuses = [client.post(url, json=body).status_code for _ in range(4)]
        assistant = next(m for m in client.get(url).json()["items"] if m["role"] == "assistant")

    # First attempt + 2 retries reach the provider; the 4th send replays the final failure.
    assert provider.calls == 3
    assert statuses[:3] == [503, 503, 503]
    assert assistant["status"] == "failed" and assistant["retryable"] is False


def test_quota_uses_the_database_clock(tutor_scenario, monkeypatch):
    # created_at comes from the database; if the app's clock runs ahead of it (Docker VM
    # drift, another host) the per-minute window must still count the earlier message.
    from datetime import datetime as real_datetime, timedelta

    from app.tutor_api import service as tutor_service

    class AppClockAhead(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return real_datetime.now(tz) + timedelta(minutes=2)

    monkeypatch.setattr(tutor_service, "datetime", AppClockAhead)
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        app.dependency_overrides[get_settings] = lambda: Settings(
            tutor_provider_mode="unconfigured", app_env="test", tutor_rate_per_minute=1,
            tutor_rate_per_day=1000)
        conversation = client.post("/api/v1/tutor/conversations",
                                   json={"course_id": str(tutor_scenario.course_id)}).json()
        path = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
        first = client.post(path, json={"client_request_id": str(uuid4()),
                                         "mode": "answer_question", "content": "Bir"})
        second = client.post(path, json={"client_request_id": str(uuid4()),
                                          "mode": "answer_question", "content": "İki"})
    assert first.status_code == 201
    assert second.status_code == 429
    assert 1 <= int(second.headers["Retry-After"]) <= 60



def test_new_conversations_per_day_are_capped(tutor_scenario):
    with tutor_scenario.as_user() as client:
        app.dependency_overrides[get_settings] = lambda: Settings(
            tutor_provider_mode="unconfigured", app_env="test", tutor_conversations_per_day=2)
        body = {"course_id": str(tutor_scenario.course_id)}
        statuses = [client.post("/api/v1/tutor/conversations", json=body) for _ in range(3)]
    assert [r.status_code for r in statuses] == [201, 201, 429]
    assert int(statuses[2].headers["Retry-After"]) > 3600  # the window is a day
    assert statuses[2].json()["code"] == "tutor_rate_limited"

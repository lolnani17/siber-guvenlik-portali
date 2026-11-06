"""tutor_api behaviour the contract promises and test_tutor_api.py does not yet cover."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select

from app.courses.models import Enrollment
from app.tutor_api.models import TutorMessage
from app.tutor_api.ports import TutorGenerationResult
from app.tutor_api.schemas import SourceReference
from tests.test_tutor_api import FakeProvider, tutor_db, tutor_scenario  # noqa: F401  (fixtures)


def _new_conversation(client, scenario) -> str:
    response = client.post(
        "/api/v1/tutor/conversations", json={"course_id": str(scenario.course_id)}
    )
    assert response.status_code == 201
    return response.json()["id"]


def _messages_path(conversation_id: str) -> str:
    return f"/api/v1/tutor/conversations/{conversation_id}/messages"


def _body(content="Soru", request_id=None) -> dict:
    return {
        "client_request_id": request_id or str(uuid4()),
        "mode": "answer_question",
        "content": content,
    }


def _run_db(scenario, work):
    async def run():
        async with scenario.db.sessions() as session, session.begin():
            return await work(session)

    return asyncio.run(run())


class Returning:
    """A provider that hands back a fixed result and counts calls."""

    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, 0

    async def generate(self, request):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result


def _citation() -> SourceReference:
    return SourceReference(document_id=uuid4(), chunk_id=uuid4(), title="Ders Notu", page=3)


# --- Invalid provider results (contract §5: 502, no raw details, not retryable)


@pytest.mark.parametrize(
    "result",
    [
        TutorGenerationResult(answer="   ", source_found=False),
        TutorGenerationResult(answer="Kaynaklı gibi", source_found=True),
        TutorGenerationResult(answer="Kaynaksız gibi", source_found=False, citations=(_citation(),)),
    ],
    ids=["blank-answer", "found-without-citations", "citations-without-found"],
)
def test_invalid_provider_result_is_a_terminal_502(tutor_scenario, result):  # noqa: F811
    provider = Returning(result)
    request_id = str(uuid4())
    with tutor_scenario.as_user(provider=provider) as client:
        path = _messages_path(_new_conversation(client, tutor_scenario))
        first = client.post(path, json=_body(request_id=request_id))
        replay = client.post(path, json=_body(request_id=request_id))

    assert first.status_code == 502 and first.json()["code"] == "tutor_provider_error"
    assert replay.status_code == 200
    message = replay.json()["assistant_message"]
    assert (message["status"], message["retryable"], message["content"]) == ("failed", False, None)
    assert provider.calls == 1


def test_unexpected_provider_exception_exposes_nothing(tutor_scenario):  # noqa: F811
    provider = Returning(error=RuntimeError("secret upstream body sk-abc"))
    with tutor_scenario.as_user(provider=provider) as client:
        path = _messages_path(_new_conversation(client, tutor_scenario))
        response = client.post(path, json=_body())

    assert response.status_code == 502 and response.json()["code"] == "tutor_provider_error"
    assert "secret" not in response.text


# --- Expired generation lease (a process died while generating)


def test_expired_pending_turn_becomes_unknown_without_a_new_generation(tutor_scenario):  # noqa: F811
    provider = FakeProvider()
    request_id = uuid4()
    with tutor_scenario.as_user(provider=provider) as client:
        conversation_id = _new_conversation(client, tutor_scenario)

        async def seed(session):
            shared = dict(conversation_id=UUID(conversation_id), turn_index=1, mode="answer_question",
                          source_found=None, citations=[])
            session.add_all([
                TutorMessage(role="user", content="Soru", status="completed",
                             client_request_id=request_id, **shared),
                TutorMessage(role="assistant", content=None, status="pending", client_request_id=None,
                             generation_expires_at=datetime.now(UTC) - timedelta(seconds=1), **shared),
            ])

        _run_db(tutor_scenario, seed)
        response = client.post(
            _messages_path(conversation_id), json=_body(request_id=str(request_id))
        )

    assert response.status_code == 200
    message = response.json()["assistant_message"]
    assert message["status"] == "failed" and message["retryable"] is False
    assert message["error_code"] == "generation_outcome_unknown"
    assert provider.calls == 0


# --- Length limits (contract §6: 4,000 characters)


def test_message_at_the_limit_is_accepted_and_one_over_is_rejected(tutor_scenario):  # noqa: F811
    provider = FakeProvider()
    with tutor_scenario.as_user(provider=provider) as client:
        path = _messages_path(_new_conversation(client, tutor_scenario))
        at_limit = client.post(path, json=_body("x" * 4000))
        over = client.post(path, json=_body("x" * 4001))

    assert at_limit.status_code == 201
    assert over.status_code == 422 and over.json()["code"] == "validation_error"
    assert provider.calls == 1  # rejected before the provider


@pytest.mark.parametrize("content", ["", "    \n "], ids=["empty", "whitespace"])
def test_empty_message_is_rejected(tutor_scenario, content):  # noqa: F811
    provider = FakeProvider()
    with tutor_scenario.as_user(provider=provider) as client:
        path = _messages_path(_new_conversation(client, tutor_scenario))
        response = client.post(path, json=_body(content))

    assert response.status_code == 422
    assert provider.calls == 0


def test_conversation_title_over_the_limit_is_rejected(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user() as client:
        response = client.post(
            "/api/v1/tutor/conversations",
            json={"course_id": str(tutor_scenario.course_id), "title": "x" * 121},
        )
    assert response.status_code == 422 and response.json()["code"] == "validation_error"


# --- Idempotency across conversations and users


def test_request_id_from_another_conversation_is_a_conflict(tutor_scenario):  # noqa: F811
    provider = FakeProvider()
    request_id = str(uuid4())
    with tutor_scenario.as_user(provider=provider) as client:
        first = _messages_path(_new_conversation(client, tutor_scenario))
        second = _messages_path(_new_conversation(client, tutor_scenario))
        assert client.post(first, json=_body(request_id=request_id)).status_code == 201
        reused = client.post(second, json=_body(request_id=request_id))

    assert reused.status_code == 409 and reused.json()["code"] == "idempotency_key_reused"
    assert provider.calls == 1


# --- Ownership and revoked access (contract §1: the same 404 every time)


def _problem_shape(response) -> tuple:
    body = response.json()
    return response.status_code, body["code"], body["detail"]


def test_foreign_and_missing_conversations_look_identical(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user() as client:
        conversation_id = _new_conversation(client, tutor_scenario)
    with tutor_scenario.as_user(who=tutor_scenario.other, provider=FakeProvider()) as client:
        for method, suffix, kwargs in [
            ("get", "", {}),
            ("get", "/messages", {}),
            ("post", "/messages", {"json": _body()}),
        ]:
            foreign = client.request(
                method, f"/api/v1/tutor/conversations/{conversation_id}{suffix}", **kwargs
            )
            missing = client.request(
                method, f"/api/v1/tutor/conversations/{uuid4()}{suffix}", **kwargs
            )
            assert foreign.status_code == 404
            assert _problem_shape(foreign) == _problem_shape(missing)


def test_removed_enrollment_closes_the_conversation_everywhere(tutor_scenario):  # noqa: F811
    provider = FakeProvider()
    with tutor_scenario.as_user(provider=provider) as client:
        conversation_id = _new_conversation(client, tutor_scenario)
        base = f"/api/v1/tutor/conversations/{conversation_id}"
        assert client.post(f"{base}/messages", json=_body()).status_code == 201
        assert provider.calls == 1

        async def remove_enrollment(session):
            await session.execute(delete(Enrollment).where(
                Enrollment.user_id == tutor_scenario.user_id,
                Enrollment.course_id == tutor_scenario.course_id,
            ))

        _run_db(tutor_scenario, remove_enrollment)

        assert client.get(base).status_code == 404
        assert client.get(f"{base}/messages").status_code == 404
        assert client.post(f"{base}/messages", json=_body()).status_code == 404
        listed = client.get("/api/v1/tutor/conversations").json()["items"]

    assert conversation_id not in [item["id"] for item in listed]
    assert provider.calls == 1


# --- Listing and pagination


def test_listing_is_filtered_by_course_and_never_shows_other_students(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user() as client:
        mine = _new_conversation(client, tutor_scenario)
        other_course = client.get(
            "/api/v1/tutor/conversations", params={"course_id": str(uuid4())}
        )
        by_course = client.get(
            "/api/v1/tutor/conversations", params={"course_id": str(tutor_scenario.course_id)}
        )
    with tutor_scenario.as_user(who=tutor_scenario.other) as client:
        others_view = client.get("/api/v1/tutor/conversations").json()["items"]

    # A course the student cannot reach simply lists nothing, so its existence is not revealed.
    assert other_course.status_code == 200 and other_course.json()["items"] == []
    assert mine in [item["id"] for item in by_course.json()["items"]]
    assert mine not in [item["id"] for item in others_view]


def test_cursor_from_another_conversation_is_not_followed(tutor_scenario):  # noqa: F811
    provider = FakeProvider()
    with tutor_scenario.as_user(provider=provider) as client:
        first = _messages_path(_new_conversation(client, tutor_scenario))
        second = _messages_path(_new_conversation(client, tutor_scenario))
        client.post(first, json=_body())
        foreign_cursor = client.get(first).json()["items"][0]["id"]
        response = client.get(second, params={"before_id": foreign_cursor})

    assert response.status_code == 404 and response.json()["code"] == "resource_not_found"


@pytest.mark.parametrize(
    ("suffix", "params"),
    [
        ("", {"limit": 0}),
        ("", {"limit": 51}),
        ("/{id}/messages", {"limit": 0}),
        ("/{id}/messages", {"limit": 101}),
        ("/{id}/messages", {"before_id": "not-a-uuid"}),
    ],
)
def test_out_of_range_pagination_is_rejected(tutor_scenario, suffix, params):  # noqa: F811
    with tutor_scenario.as_user() as client:
        conversation_id = _new_conversation(client, tutor_scenario)
        response = client.get(
            "/api/v1/tutor/conversations" + suffix.format(id=conversation_id), params=params
        )
    assert response.status_code == 422 and response.json()["code"] == "validation_error"


# --- What is stored


def test_citations_are_stored_and_returned_as_the_provider_gave_them(tutor_scenario):  # noqa: F811
    citation = _citation()
    provider = Returning(TutorGenerationResult(answer="Cevap [1].", source_found=True, citations=(citation,)))
    with tutor_scenario.as_user(provider=provider) as client:
        path = _messages_path(_new_conversation(client, tutor_scenario))
        sent = client.post(path, json=_body()).json()["assistant_message"]
        stored = next(m for m in client.get(path).json()["items"] if m["role"] == "assistant")

    assert sent["citations"] == stored["citations"]
    assert stored["citations"][0]["chunk_id"] == str(citation.chunk_id)
    assert stored["citations"][0]["page"] == 3
    assert stored["source_found"] is True and stored["is_mock"] is False


def test_failed_answer_keeps_no_partial_content(tutor_scenario):  # noqa: F811
    provider = Returning(error=TimeoutError())
    with tutor_scenario.as_user(provider=provider) as client:
        path = _messages_path(_new_conversation(client, tutor_scenario))
        client.post(path, json=_body())

        async def stored(session):
            return (await session.execute(select(TutorMessage).where(
                TutorMessage.role == "assistant",
                TutorMessage.conversation_id == UUID(path.split("/")[-2]),
            ))).scalar_one()

        message = _run_db(tutor_scenario, stored)

    assert (message.status, message.content, message.citations) == ("failed", None, [])
    assert message.generation_expires_at is None

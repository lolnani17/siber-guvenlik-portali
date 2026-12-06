"""Students rate their own completed answers; nothing else can be rated."""

import asyncio
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.auth.schemas import CurrentUser
from app.tutor_api.models import TutorMessage
from tests.test_tutor_api import FakeProvider, tutor_db, tutor_scenario  # noqa: F401  (fixtures)


def _answer(client, scenario, provider_fail=False):
    conversation = client.post(
        "/api/v1/tutor/conversations", json={"course_id": str(scenario.course_id)}
    ).json()
    path = f"/api/v1/tutor/conversations/{conversation['id']}/messages"
    client.post(path, json={
        "client_request_id": str(uuid4()), "mode": "answer_question", "content": "Soru",
    })
    items = client.get(path).json()["items"]
    return path, next(m for m in items if m["role"] == "assistant"), next(m for m in items if m["role"] == "user")


def _rate(client, message_id, rating):
    return client.put(f"/api/v1/tutor/messages/{message_id}/feedback", json={"rating": rating})


def test_rating_is_stored_changed_and_taken_back(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        path, answer, _ = _answer(client, tutor_scenario)
        assert answer["feedback"] is None

        assert _rate(client, answer["id"], 1).json()["feedback"] == 1
        assert next(m for m in client.get(path).json()["items"] if m["id"] == answer["id"])["feedback"] == 1
        assert _rate(client, answer["id"], -1).json()["feedback"] == -1
        assert _rate(client, answer["id"], None).json()["feedback"] is None

        async def stored():
            async with tutor_scenario.db.sessions() as session:
                return await session.scalar(
                    select(TutorMessage.feedback_at).where(TutorMessage.id == UUID(answer["id"]))
                )

        assert asyncio.run(stored()) is None  # a withdrawn rating leaves no timestamp


@pytest.mark.parametrize("rating", [0, 2, -2, "1", True])
def test_only_helpful_or_not_helpful_is_accepted(tutor_scenario, rating):  # noqa: F811
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        _, answer, _ = _answer(client, tutor_scenario)
        response = _rate(client, answer["id"], rating)
    assert response.status_code == 422 and response.json()["code"] == "validation_error"


def test_unknown_fields_and_a_missing_rating_are_rejected(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        _, answer, _ = _answer(client, tutor_scenario)
        url = f"/api/v1/tutor/messages/{answer['id']}/feedback"
        assert client.put(url, json={}).status_code == 422
        assert client.put(url, json={"rating": 1, "user_id": str(uuid4())}).status_code == 422


def test_another_students_answer_looks_missing(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        _, answer, _ = _answer(client, tutor_scenario)
    with tutor_scenario.as_user(who=tutor_scenario.other) as client:
        foreign = _rate(client, answer["id"], 1)
        missing = _rate(client, uuid4(), 1)
    assert foreign.status_code == 404
    assert foreign.json()["code"] == missing.json()["code"] == "resource_not_found"
    assert foreign.json()["detail"] == missing.json()["detail"]


def test_questions_and_failed_answers_cannot_be_rated(tutor_scenario):  # noqa: F811
    from app.tutor_api.ports import TutorProviderError

    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        _, _, question = _answer(client, tutor_scenario)
        assert _rate(client, question["id"], 1).status_code == 404
    with tutor_scenario.as_user(provider=FakeProvider(fail=TutorProviderError())) as client:
        _, failed, _ = _answer(client, tutor_scenario)
        assert failed["status"] == "failed"
        assert _rate(client, failed["id"], 1).status_code == 404


def test_teachers_cannot_rate(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        _, answer, _ = _answer(client, tutor_scenario)
    teacher = CurrentUser(sub=tutor_scenario.identity.sub, roles=frozenset({"teacher"}))
    with tutor_scenario.as_user(who=teacher) as client:
        response = _rate(client, answer["id"], 1)
    assert response.status_code == 403 and response.json()["code"] == "student_role_required"


def test_rating_an_answer_does_not_change_the_answer(tutor_scenario):  # noqa: F811
    with tutor_scenario.as_user(provider=FakeProvider()) as client:
        path, answer, _ = _answer(client, tutor_scenario)
        _rate(client, answer["id"], -1)
        after = next(m for m in client.get(path).json()["items"] if m["id"] == answer["id"])
    for field in ("content", "status", "citations", "source_found", "turn_index"):
        assert after[field] == answer[field]

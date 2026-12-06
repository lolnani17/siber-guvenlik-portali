import asyncio
import os
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.courses.models import Course, Enrollment
from app.db.session import get_db_session
from app.main import app
from app.quizzes.models import (
    Quiz,
    QuizAttempt,
    QuizAttemptAnswer,
    QuizOption,
    QuizQuestion,
    QuizQuestionSource,
)
from app.quizzes import service as quiz_service
from app.quizzes.schemas import (
    AnswerVisibility,
    QuestionCreate,
    QuizCreate,
)
from app.quizzes.service import student_quiz_read, teacher_quiz_read
from app.users.models import User


TEST_URL = os.getenv("COURSE_TEST_DATABASE_URL")
QUIZ_TABLES = [
    Quiz.__table__,
    QuizQuestion.__table__,
    QuizOption.__table__,
    QuizQuestionSource.__table__,
    QuizAttempt.__table__,
    QuizAttemptAnswer.__table__,
]


def test_question_requires_exactly_four_distinct_options_and_valid_key():
    options = [{"id": key, "text": f"Choice {key}"} for key in "abcd"]
    question = QuestionCreate(
        prompt="Which is safe?", options=options, correct_option_id="b"
    )
    assert len(question.options) == 4

    with pytest.raises(ValueError):
        QuestionCreate(prompt="Bad", options=options[:3], correct_option_id="b")
    with pytest.raises(ValueError):
        QuestionCreate(
            prompt="Bad",
            options=[options[0], options[0], options[2], options[3]],
            correct_option_id="b",
        )
    with pytest.raises(ValueError):
        QuestionCreate(prompt="Bad", options=options, correct_option_id="z")


def test_quiz_rejects_naive_dates_and_after_close_without_close_time():
    question = {
        "prompt": "Q",
        "options": [{"id": key, "text": key} for key in "abcd"],
        "correct_option_id": "a",
    }
    with pytest.raises(ValueError):
        QuizCreate(title="Quiz", questions=[question], opens_at=datetime(2026, 12, 5))
    with pytest.raises(ValueError):
        QuizCreate(
            title="Quiz",
            questions=[question],
            answer_visibility=AnswerVisibility.AFTER_CLOSE,
        )


def test_student_quiz_serialization_never_contains_answer_key():
    option_rows = [
        QuizOption(id=uuid4(), option_key=key, position=index, text=f"Choice {key}")
        for index, key in enumerate("abcd", start=1)
    ]
    question = QuizQuestion(
        id=uuid4(),
        position=1,
        prompt="Which is safe?",
        correct_option_key="b",
        explanation="Secret explanation",
        origin="teacher",
        approval_status="not_required",
        options=option_rows,
        sources=[],
    )
    now = datetime.now(UTC)
    quiz = Quiz(
        id=uuid4(),
        course_id=uuid4(),
        created_by_user_id=uuid4(),
        mode="teacher",
        status="published",
        title="Quiz",
        description=None,
        attempt_limit=1,
        answer_visibility="after_submission",
        opens_at=None,
        closes_at=None,
        created_at=now,
        updated_at=now,
        questions=[question],
    )

    student = student_quiz_read(quiz).model_dump(mode="json")
    teacher = teacher_quiz_read(quiz).model_dump(mode="json")
    assert "correct_option_id" not in str(student)
    assert "Secret explanation" not in str(student)
    assert student["questions"][0]["options"][1]["id"] == "b"
    assert teacher["questions"][0]["correct_option_id"] == "b"


def test_quiz_routes_require_auth_and_teacher_role():
    course_id = uuid4()
    with TestClient(app) as client:
        anonymous = client.get(f"/api/v1/courses/{course_id}/quizzes")
    assert anonymous.status_code == 401
    assert anonymous.headers["content-type"].startswith("application/problem+json")

    student_identity = CurrentUser(sub="quiz-nonteacher", roles=frozenset({"student"}))
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[current_user] = lambda: student_identity
    try:
        with TestClient(app) as client:
            denied = client.post(
                f"/api/v1/courses/{course_id}/quizzes", json=_quiz_payload()
            )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
    assert denied.status_code == 403
    assert denied.headers["content-type"].startswith("application/problem+json")


@pytest.fixture(scope="module")
def quiz_test_database():
    if not TEST_URL:
        pytest.skip("COURSE_TEST_DATABASE_URL is required for PostgreSQL quiz integration tests.")
    parsed = urlsplit(TEST_URL)
    database_name = unquote(parsed.path.lstrip("/")).lower()
    if parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or "test" not in database_name:
        pytest.fail("Quiz tests require a loopback PostgreSQL database with 'test' in its name.")
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare_schema():
        async with engine.begin() as connection:
            actual = (await connection.exec_driver_sql("select current_database()")).scalar_one()
            if actual.lower() != database_name:
                raise AssertionError("Connected database differs from the explicitly configured test target.")
            present = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
            missing_parents = {"users", "courses", "enrollments"} - present
            if missing_parents:
                raise AssertionError(
                    "The isolated test DB must already have the main migrations through course enrollment."
                )
            created = []
            for table in QUIZ_TABLES:
                if table.name not in present:
                    await connection.run_sync(table.create)
                    created.append(table)
        return created

    created_tables = asyncio.run(prepare_schema())
    yield SimpleNamespace(engine=engine, sessions=sessions)

    async def cleanup_schema():
        if created_tables:
            async with engine.begin() as connection:
                for table in reversed(created_tables):
                    await connection.run_sync(table.drop, checkfirst=True)
        await engine.dispose()

    asyncio.run(cleanup_schema())


@pytest.fixture
def quiz_scenario(quiz_test_database):
    suffix = uuid4().hex
    ids = {key: uuid4() for key in ("teacher", "other_teacher", "student", "other_student")}
    course_ids = {key: uuid4() for key in ("owned", "other")}
    subs = {key: f"quiz-{key}-{suffix}" for key in ids}
    users = [
        User(id=ids[key], keycloak_sub=subs[key], display_name=key)
        for key in ids
    ]
    courses = [
        Course(
            id=course_ids[key],
            code=f"QZ-{key[:3].upper()}-{suffix[:8]}",
            term="2026-Fall",
            title=f"{key} quiz course",
            owner_user_id=ids["teacher" if key == "owned" else "other_teacher"],
        )
        for key in course_ids
    ]

    async def seed():
        async with quiz_test_database.sessions() as session, session.begin():
            session.add_all(users + courses)
            session.add_all(
                [
                    Enrollment(user_id=ids["student"], course_id=course_ids["owned"]),
                    Enrollment(user_id=ids["other_student"], course_id=course_ids["other"]),
                ]
            )

    asyncio.run(seed())
    identities = {
        key: CurrentUser(sub=subs[key], roles=frozenset({
            "teacher" if key in {"teacher", "other_teacher"} else "student"
        }))
        for key in ids
    }

    @contextmanager
    def api_as(identity):
        previous = app.dependency_overrides.copy()

        async def override_session():
            async with quiz_test_database.sessions() as session:
                yield session

        app.dependency_overrides[get_db_session] = override_session
        app.dependency_overrides[current_user] = lambda: identity
        try:
            with TestClient(app) as client:
                yield client
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)

    scenario = SimpleNamespace(
        suffix=suffix,
        ids=ids,
        subs=subs,
        course_ids=course_ids,
        identities=identities,
        api_as=api_as,
        database=quiz_test_database,
    )
    yield scenario

    async def cleanup():
        async with quiz_test_database.sessions() as session, session.begin():
            quiz_ids = select(Quiz.id).where(Quiz.course_id.in_(list(course_ids.values())))
            attempt_ids = select(QuizAttempt.id).where(QuizAttempt.quiz_id.in_(quiz_ids))
            await session.execute(delete(QuizAttemptAnswer).where(QuizAttemptAnswer.attempt_id.in_(attempt_ids)))
            await session.execute(delete(QuizAttempt).where(QuizAttempt.quiz_id.in_(quiz_ids)))
            await session.execute(delete(Quiz).where(Quiz.course_id.in_(list(course_ids.values()))))
            await session.execute( delete(Enrollment).where(Enrollment.course_id.in_(list(course_ids.values()))) )
            await session.execute(delete(Course).where(Course.id.in_(list(course_ids.values()))))
            await session.execute(delete(User).where(User.id.in_(list(ids.values()))))

    asyncio.run(cleanup())


def _quiz_payload(*, title="Security quiz", visibility="after_submission"):
    return {
        "title": title,
        "description": "MCQ test",
        "attempt_limit": 1,
        "answer_visibility": visibility,
        "questions": [
            {
                "prompt": "Which option is correct?",
                "options": [{"id": key, "text": f"Choice {key}"} for key in "abcd"],
                "correct_option_id": "b",
                "explanation": "Only after submission.",
            }
        ],
    }


def test_teacher_crud_publish_and_student_visibility(quiz_scenario):
    s = quiz_scenario
    owned_path = f"/api/v1/courses/{s.course_ids['owned']}/quizzes"
    other_course_path = f"/api/v1/courses/{s.course_ids['other']}/quizzes"
    with s.api_as(s.identities["teacher"]) as teacher:
        created = teacher.post(owned_path, json=_quiz_payload())
        assert created.status_code == 201
        quiz = created.json()
        assert quiz["status"] == "draft"
        assert quiz["questions"][0]["correct_option_id"] == "b"
        quiz_id = quiz["id"]
        assert teacher.patch(f"{owned_path}/{quiz_id}", json={"title": "Updated"}).status_code == 200
        assert teacher.post(f"{owned_path}/{quiz_id}/publish").status_code == 200

    with s.api_as(s.identities["other_teacher"]) as other_teacher:
        assert other_teacher.get(f"/api/v1/courses/{s.course_ids['owned']}/quizzes/{quiz_id}").status_code == 404
        assert other_teacher.post(other_course_path, json=_quiz_payload()).status_code == 201

    with s.api_as(s.identities["student"]) as student:
        listed = student.get(owned_path)
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["items"]] == [quiz_id]
        read = student.get(f"{owned_path}/{quiz_id}")
        assert read.status_code == 200
        serialized = str(read.json())
        assert "correct_option_id" not in serialized
        assert "Only after submission." not in serialized
        assert student.get(other_course_path).status_code == 404


def test_mcq_validation_and_attempt_submission_are_private_and_idempotent(quiz_scenario):
    s = quiz_scenario
    path = f"/api/v1/courses/{s.course_ids['owned']}/quizzes"
    with s.api_as(s.identities["teacher"]) as teacher:
        invalid = _quiz_payload()
        invalid["questions"][0]["options"] = invalid["questions"][0]["options"][:3]
        assert teacher.post(path, json=invalid).status_code == 422
        created = teacher.post(path, json=_quiz_payload())
        quiz_id = created.json()["id"]
        teacher.post(f"{path}/{quiz_id}/publish")

    with s.api_as(s.identities["student"]) as student:
        start_body = {"client_request_id": str(uuid4())}
        first = student.post(f"/api/v1/quizzes/{quiz_id}/attempts", json=start_body)
        assert first.status_code == 201
        attempt_id = first.json()["id"]
        assert "correct_option_id" not in str(first.json())
        replay_start = student.post(f"/api/v1/quizzes/{quiz_id}/attempts", json=start_body)
        assert replay_start.status_code == 200
        assert replay_start.json()["id"] == attempt_id

        question_id = first.json()["questions"][0]["id"]
        saved = student.put(
            f"/api/v1/quiz-attempts/{attempt_id}/answers",
            json={"answers": [{"question_id": question_id, "selected_option_id": "b"}]},
        )
        assert saved.status_code == 200
        assert "correct_option_id" not in str(saved.json())
        submit_body = {"client_request_id": str(uuid4())}
        submitted = student.post(
            f"/api/v1/quiz-attempts/{attempt_id}/submit", json=submit_body
        )
        assert submitted.status_code == 201
        assert submitted.json()["score_points"] == 1
        assert submitted.json()["max_points"] == 1
        assert submitted.json()["answers"][0]["correct_option_id"] == "b"
        replay = student.post(f"/api/v1/quiz-attempts/{attempt_id}/submit", json=submit_body)
        assert replay.status_code == 200
        assert replay.json()["score_points"] == 1
        assert student.post(
            f"/api/v1/quizzes/{quiz_id}/attempts", json={"client_request_id": str(uuid4())}
        ).status_code == 409


def test_attempt_limit_and_published_quiz_immutability(quiz_scenario):
    s = quiz_scenario
    path = f"/api/v1/courses/{s.course_ids['owned']}/quizzes"
    with s.api_as(s.identities["teacher"]) as teacher:
        quiz_id = teacher.post(path, json=_quiz_payload()).json()["id"]
        teacher.post(f"{path}/{quiz_id}/publish")
        changed = teacher.patch(f"{path}/{quiz_id}", json={"title": "Changed"})
        assert changed.status_code == 409
    with s.api_as(s.identities["student"]) as student:
        first = student.post(
            f"/api/v1/quizzes/{quiz_id}/attempts", json={"client_request_id": str(uuid4())}
        )
        assert first.status_code == 201
        denied = student.post(
            f"/api/v1/quizzes/{quiz_id}/attempts", json={"client_request_id": str(uuid4())}
        )
        assert denied.status_code == 409


def test_concurrent_attempt_starts_respect_limit_atomically(quiz_scenario):
    s = quiz_scenario
    path = f"/api/v1/courses/{s.course_ids['owned']}/quizzes"
    with s.api_as(s.identities["teacher"]) as teacher:
        quiz_id = teacher.post(path, json=_quiz_payload()).json()["id"]
        teacher.post(f"{path}/{quiz_id}/publish")

    async def start(request_id):
        async with s.database.sessions() as session:
            try:
                return await quiz_service.start_attempt(
                    session,
                    quiz_id=UUID(quiz_id),
                    identity=s.identities["student"],
                    client_request_id=request_id,
                )
            except quiz_service.QuizConflict as exc:
                return exc

    async def start_both():
        return await asyncio.gather(start(uuid4()), start(uuid4()))

    results = asyncio.run(start_both())
    assert sum(not isinstance(result, Exception) for result in results) == 1
    assert sum(isinstance(result, quiz_service.QuizConflict) for result in results) == 1


def test_wrong_student_cannot_read_another_students_attempt(quiz_scenario):
    s = quiz_scenario
    path = f"/api/v1/courses/{s.course_ids['owned']}/quizzes"
    with s.api_as(s.identities["teacher"]) as teacher:
        quiz_id = teacher.post(path, json=_quiz_payload()).json()["id"]
        teacher.post(f"{path}/{quiz_id}/publish")
    with s.api_as(s.identities["student"]) as student:
        attempt = student.post(
            f"/api/v1/quizzes/{quiz_id}/attempts", json={"client_request_id": str(uuid4())}
        )
        attempt_id = attempt.json()["id"]
    with s.api_as(s.identities["other_student"]) as other_student:
        assert other_student.get(f"/api/v1/quiz-attempts/{attempt_id}").status_code == 404


def test_never_answer_visibility_does_not_reveal_key_after_submission(quiz_scenario):
    s = quiz_scenario
    path = f"/api/v1/courses/{s.course_ids['owned']}/quizzes"
    with s.api_as(s.identities["teacher"]) as teacher:
        quiz_id = teacher.post(path, json=_quiz_payload(visibility="never")).json()["id"]
        teacher.post(f"{path}/{quiz_id}/publish")
    with s.api_as(s.identities["student"]) as student:
        started = student.post(
            f"/api/v1/quizzes/{quiz_id}/attempts", json={"client_request_id": str(uuid4())}
        ).json()
        qid = started["questions"][0]["id"]
        student.put(
            f"/api/v1/quiz-attempts/{started['id']}/answers",
            json={"answers": [{"question_id": qid, "selected_option_id": "b"}]},
        )
        result = student.post(
            f"/api/v1/quiz-attempts/{started['id']}/submit",
            json={"client_request_id": str(uuid4())},
        )
        assert result.status_code == 201
        assert "correct_option_id" not in result.json()["answers"][0]

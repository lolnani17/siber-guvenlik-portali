"""Assignments and teacher-approved rubric grading (M3)."""

import asyncio
import os
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, inspect, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.assignments.models import Assignment, AssignmentSubmission
from app.assignments.schemas import AssignmentCreate, AssignmentUpdate, SubmissionWrite
from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.courses.models import Course, Enrollment
from app.db.session import get_db_session
from app.main import app
from app.users.models import User

TEST_URL = os.getenv("COURSE_TEST_DATABASE_URL")
TABLES = [Assignment.__table__, AssignmentSubmission.__table__]
RUBRIC = [
    {"criterion_id": "correctness", "description": "Teknik doğruluk", "max_points": 6},
    {"criterion_id": "example", "description": "Güvenli sorgu örneği", "max_points": 4},
]


def _payload(**overrides):
    return {
        "title": "Parametreli SQL",
        "instructions": "Savunmayı açıklayın ve bir örnek verin.",
        "due_at": None,
        "rubric": RUBRIC,
        **overrides,
    }


# --- request validation (no database) --------------------------------------------------------


def test_rubric_ids_must_be_unique_and_well_formed():
    with pytest.raises(ValidationError):
        AssignmentCreate(**_payload(rubric=[RUBRIC[0], RUBRIC[0]]))
    with pytest.raises(ValidationError):
        AssignmentCreate(**_payload(rubric=[{**RUBRIC[0], "criterion_id": "Has Space"}]))
    with pytest.raises(ValidationError):
        AssignmentCreate(**_payload(rubric=[]))
    with pytest.raises(ValidationError):
        AssignmentCreate(**_payload(rubric=[{**RUBRIC[0], "max_points": 0}]))


def test_due_date_needs_a_timezone():
    with pytest.raises(ValidationError):
        AssignmentCreate(**_payload(due_at=datetime(2026, 12, 20, 20, 0)))
    assert AssignmentCreate(**_payload(due_at=datetime(2026, 12, 20, 20, 0, tzinfo=UTC))).due_at


def test_update_cannot_null_a_required_field_but_may_clear_the_due_date():
    with pytest.raises(ValidationError):
        AssignmentUpdate(title=None)
    assert AssignmentUpdate(due_at=None).model_fields_set == {"due_at"}


def test_submission_text_keeps_whitespace_but_cannot_be_blank_or_too_long():
    assert SubmissionWrite(client_request_id=uuid4(), text="  kod:\n    pass\n").text == "  kod:\n    pass\n"
    with pytest.raises(ValidationError):
        SubmissionWrite(client_request_id=uuid4(), text="   \n ")
    with pytest.raises(ValidationError):
        SubmissionWrite(client_request_id=uuid4(), text="x" * 20_001)


def test_routes_need_a_token_and_the_right_role():
    course_id = uuid4()
    with TestClient(app) as client:
        anonymous = client.get(f"/api/v1/courses/{course_id}/assignments")
    assert anonymous.status_code == 401
    assert anonymous.headers["content-type"].startswith("application/problem+json")
    assert anonymous.json()["type"] == "urn:portal:assignment:error:unauthorized"

    student = CurrentUser(sub="assign-nonteacher", roles=frozenset({"student"}))
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[current_user] = lambda: student
    try:
        with TestClient(app) as client:
            denied = client.post(f"/api/v1/courses/{course_id}/assignments", json=_payload())
            grade = client.put(f"/api/v1/assignment-submissions/{uuid4()}/grade", json={"criteria": []})
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
    assert denied.status_code == 403 and denied.json()["code"] == "insufficient_role"
    assert grade.status_code == 422  # an empty grade is refused before any lookup


def test_admin_without_teacher_role_cannot_approve():
    admin = CurrentUser(sub="assign-admin", roles=frozenset({"admin"}))
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            response = client.post(f"/api/v1/assignment-submissions/{uuid4()}/grade/approve")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
    assert response.status_code == 403


# --- PostgreSQL integration ------------------------------------------------------------------


@pytest.fixture(scope="module")
def assignment_database():
    if not TEST_URL:
        pytest.skip("COURSE_TEST_DATABASE_URL is required for PostgreSQL assignment tests.")
    parsed = urlsplit(TEST_URL)
    database_name = unquote(parsed.path.lstrip("/")).lower()
    if parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or "test" not in database_name:
        pytest.fail("Assignment tests require a loopback PostgreSQL database with 'test' in its name.")
    engine = create_async_engine(TEST_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare():
        async with engine.begin() as connection:
            present = await connection.run_sync(lambda c: set(inspect(c).get_table_names()))
            if {"users", "courses", "enrollments"} - present:
                raise AssertionError("The isolated test DB must already have the main migrations.")
            created = []
            for table in TABLES:
                if table.name not in present:
                    await connection.run_sync(table.create)
                    created.append(table)
            return created

    created = asyncio.run(prepare())
    yield sessions

    async def cleanup():
        async with engine.begin() as connection:
            for table in reversed(created):
                await connection.run_sync(table.drop, checkfirst=True)
        await engine.dispose()

    asyncio.run(cleanup())


@pytest.fixture
def scenario(assignment_database):
    sessions = assignment_database
    suffix = uuid4().hex[:8]
    keys = ("teacher", "other_teacher", "student", "classmate", "outsider")
    ids = {key: uuid4() for key in keys}
    subs = {key: f"assign-{key}-{suffix}" for key in keys}
    course_ids = {"owned": uuid4(), "other": uuid4()}

    async def seed():
        async with sessions() as session, session.begin():
            session.add_all(
                User(id=ids[key], keycloak_sub=subs[key], display_name=f"{key} {suffix}") for key in keys
            )
            session.add_all(
                [
                    Course(id=course_ids["owned"], code=f"AS-{suffix}", term="2026-Fall", title="Owned",
                           owner_user_id=ids["teacher"]),
                    Course(id=course_ids["other"], code=f"AO-{suffix}", term="2026-Fall", title="Other",
                           owner_user_id=ids["other_teacher"]),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    Enrollment(user_id=ids["student"], course_id=course_ids["owned"]),
                    Enrollment(user_id=ids["classmate"], course_id=course_ids["owned"]),
                    Enrollment(user_id=ids["outsider"], course_id=course_ids["other"]),
                ]
            )

    asyncio.run(seed())
    roles = {"teacher": "teacher", "other_teacher": "teacher"}
    identities = {
        key: CurrentUser(sub=subs[key], roles=frozenset({roles.get(key, "student")})) for key in keys
    }

    identities["other_teacher_admin"] = CurrentUser(
        sub=subs["other_teacher"], roles=frozenset({"teacher", "admin"})
    )

    @contextmanager
    def api_as(key):
        previous = app.dependency_overrides.copy()

        async def session_override():
            async with sessions() as session:
                yield session

        app.dependency_overrides[get_db_session] = session_override
        app.dependency_overrides[current_user] = lambda: identities[key]
        try:
            with TestClient(app) as client:
                yield client
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)

    yield SimpleNamespace(ids=ids, course_ids=course_ids, api_as=api_as, sessions=sessions)

    async def cleanup():
        async with sessions() as session, session.begin():
            assignment_ids = select(Assignment.id).where(Assignment.course_id.in_(list(course_ids.values())))
            await session.execute(
                delete(AssignmentSubmission).where(AssignmentSubmission.assignment_id.in_(assignment_ids))
            )
            await session.execute(delete(Assignment).where(Assignment.course_id.in_(list(course_ids.values()))))
            await session.execute(delete(Enrollment).where(Enrollment.course_id.in_(list(course_ids.values()))))
            await session.execute(delete(Course).where(Course.id.in_(list(course_ids.values()))))
            await session.execute(delete(User).where(User.id.in_(list(ids.values()))))

    asyncio.run(cleanup())


def _published(s, **overrides) -> str:
    path = f"/api/v1/courses/{s.course_ids['owned']}/assignments"
    with s.api_as("teacher") as teacher:
        created = teacher.post(path, json=_payload(**overrides))
        assert created.status_code == 201, created.text
        assignment_id = created.json()["id"]
        assert teacher.post(f"{path}/{assignment_id}/publish").status_code == 200
    return assignment_id


def _submit(client, assignment_id, text, key=None):
    return client.put(
        f"/api/v1/assignments/{assignment_id}/submissions/me",
        json={"client_request_id": str(key or uuid4()), "text": text},
    )


def _grade(points=(5, 3)):
    return {
        "criteria": [
            {"criterion_id": "correctness", "points": points[0], "feedback": "İyi açıklama."},
            {"criterion_id": "example", "points": points[1]},
        ],
        "overall_feedback": "Açık ve doğru.",
    }


def test_drafts_are_private_to_the_owner_until_published(scenario):
    s = scenario
    path = f"/api/v1/courses/{s.course_ids['owned']}/assignments"
    with s.api_as("teacher") as teacher:
        created = teacher.post(path, json=_payload())
        assert created.status_code == 201
        body = created.json()
        assert body["status"] == "draft" and body["max_points"] == 10
        assert body["counts"] == {"students": 2, "submitted": 0, "pending_approval": 0, "approved": 0}
        assignment_id = body["id"]
        edited = teacher.patch(f"{path}/{assignment_id}", json={"rubric": RUBRIC[:1], "title": "Yeni"})
        assert edited.status_code == 200 and edited.json()["max_points"] == 6

    with s.api_as("student") as student:
        assert student.get(path).json()["items"] == []
        assert student.get(f"{path}/{assignment_id}").status_code == 404
        assert _submit(student, assignment_id, "erken").status_code == 404
    with s.api_as("other_teacher") as other:
        assert other.get(f"{path}/{assignment_id}").status_code == 404
        assert other.post(path, json=_payload()).status_code == 404

    with s.api_as("teacher") as teacher:
        published = teacher.post(f"{path}/{assignment_id}/publish")
        assert published.status_code == 200 and published.json()["published_at"]
        assert teacher.post(f"{path}/{assignment_id}/publish").status_code == 200  # no-op
        locked = teacher.patch(f"{path}/{assignment_id}", json={"title": "Geç"})
        assert locked.status_code == 409 and locked.json()["code"] == "assignment_not_draft"

    with s.api_as("student") as student:
        listed = student.get(path).json()["items"]
        assert [(i["id"], i["submission_status"], i["counts"]) for i in listed] == [
            (assignment_id, "not_submitted", None)
        ]
    with s.api_as("outsider") as outsider:
        assert outsider.get(path).status_code == 404
        assert _submit(outsider, assignment_id, "başka ders").status_code == 404


def test_submission_is_idempotent_and_editable_until_graded(scenario):
    s = scenario
    assignment_id = _published(s)
    key = uuid4()
    with s.api_as("student") as student:
        first = _submit(student, assignment_id, "İlk cevap", key)
        assert first.status_code == 201 and first.headers["cache-control"] == "no-store"
        replay = _submit(student, assignment_id, "İlk cevap", key)
        assert replay.status_code == 200 and replay.json()["id"] == first.json()["id"]
        reused = _submit(student, assignment_id, "Başka metin", key)
        assert reused.status_code == 409 and reused.json()["code"] == "idempotency_key_reused"
        updated = _submit(student, assignment_id, "Düzeltilmiş cevap")
        assert updated.status_code == 200 and updated.json()["text"] == "Düzeltilmiş cevap"
        mine = student.get(f"/api/v1/assignments/{assignment_id}/submissions/me").json()
        assert mine["status"] == "submitted" and mine["grade"] is None
    with s.api_as("classmate") as classmate:
        assert classmate.get(f"/api/v1/assignments/{assignment_id}/submissions/me").status_code == 404


def test_grade_is_hidden_until_the_teacher_approves_it_and_then_frozen(scenario):
    s = scenario
    assignment_id = _published(s)
    with s.api_as("student") as student:
        assert _submit(student, assignment_id, "Parametreli sorgu değeri ayrı bağlar.").status_code == 201
    with s.api_as("classmate") as classmate:
        assert _submit(classmate, assignment_id, "Kısa cevap").status_code == 201

    roster_path = f"/api/v1/courses/{s.course_ids['owned']}/assignments/{assignment_id}/submissions"
    with s.api_as("teacher") as teacher:
        roster = teacher.get(roster_path).json()
        assert roster["total"] == 2
        mine = next(i for i in roster["items"] if i["student"]["user_id"] == str(s.ids["student"]))
        submission_id = mine["submission"]["id"]
        classmate_submission = next(
            i for i in roster["items"] if i["student"]["user_id"] == str(s.ids["classmate"])
        )["submission"]["id"]

        missing = teacher.put(f"/api/v1/assignment-submissions/{submission_id}/grade",
                              json={"criteria": _grade()["criteria"][:1]})
        assert missing.status_code == 422
        too_many = teacher.put(f"/api/v1/assignment-submissions/{submission_id}/grade", json=_grade((7, 3)))
        assert too_many.status_code == 422
        early = teacher.post(f"/api/v1/assignment-submissions/{classmate_submission}/grade/approve")
        assert early.status_code == 409 and early.json()["code"] == "grade_missing"

        graded = teacher.put(f"/api/v1/assignment-submissions/{submission_id}/grade", json=_grade())
        assert graded.status_code == 200
        grade = graded.json()["submission"]
        assert grade["status"] == "pending_approval"
        assert grade["grade"]["total_points"] == 8 and grade["grade"]["max_points"] == 10
        assert [c["max_points"] for c in grade["grade"]["criteria"]] == [6, 4]

    with s.api_as("student") as student:
        hidden = student.get(f"/api/v1/assignments/{assignment_id}/submissions/me").json()
        assert hidden["status"] == "submitted" and hidden["grade"] is None  # provisional stays private
        locked = _submit(student, assignment_id, "Geç düzeltme")
        assert locked.status_code == 409 and locked.json()["code"] == "submission_locked"
    with s.api_as("other_teacher") as other:
        assert other.post(f"/api/v1/assignment-submissions/{submission_id}/grade/approve").status_code == 404
        assert other.get(roster_path).status_code == 404
    with s.api_as("student") as student:
        assert student.get(roster_path).status_code == 403

    with s.api_as("other_teacher_admin") as other:
        assert other.post(f"/api/v1/assignment-submissions/{submission_id}/grade/approve").status_code == 404
    with s.api_as("student") as student:
        assert student.get(f"/api/v1/assignments/{assignment_id}/submissions/me").json()["grade"] is None

    with s.api_as("teacher") as teacher:
        approved = teacher.post(f"/api/v1/assignment-submissions/{submission_id}/grade/approve")
        assert approved.status_code == 200
        assert approved.json()["submission"]["status"] == "approved"
        assert teacher.post(f"/api/v1/assignment-submissions/{submission_id}/grade/approve").status_code == 200
        frozen = teacher.put(f"/api/v1/assignment-submissions/{submission_id}/grade", json=_grade((1, 1)))
        assert frozen.status_code == 409 and frozen.json()["code"] == "grade_finalized"
        counts = teacher.get(f"/api/v1/courses/{s.course_ids['owned']}/assignments").json()["items"][0]["counts"]
        assert counts == {"students": 2, "submitted": 2, "pending_approval": 0, "approved": 1}

    with s.api_as("student") as student:
        final = student.get(f"/api/v1/assignments/{assignment_id}/submissions/me").json()
        assert final["status"] == "graded"
        assert final["grade"]["total_points"] == 8 and final["grade"]["overall_feedback"] == "Açık ve doğru."
        listed = student.get(f"/api/v1/courses/{s.course_ids['owned']}/assignments").json()["items"]
        assert listed[0]["submission_status"] == "graded"


def test_no_submission_after_the_due_date(scenario):
    s = scenario
    assignment_id = _published(s, due_at=(datetime.now(UTC) - timedelta(minutes=1)).isoformat())
    with s.api_as("student") as student:
        late = _submit(student, assignment_id, "Geç kaldım")
        assert late.status_code == 409 and late.json()["code"] == "deadline_passed"


def test_roster_lists_students_who_have_not_submitted(scenario):
    s = scenario
    assignment_id = _published(s)
    with s.api_as("student") as student:
        assert _submit(student, assignment_id, "Cevap").status_code == 201
    with s.api_as("teacher") as teacher:
        items = teacher.get(
            f"/api/v1/courses/{s.course_ids['owned']}/assignments/{assignment_id}/submissions"
        ).json()["items"]
    by_student = {i["student"]["user_id"]: i["submission"] for i in items}
    assert by_student[str(s.ids["classmate"])] is None
    assert by_student[str(s.ids["student"])]["text"] == "Cevap"
    assert str(s.ids["outsider"]) not in by_student

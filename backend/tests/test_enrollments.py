import asyncio
import os
from contextlib import contextmanager
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.deps import current_user
from app.auth.keycloak_admin import KeycloakAdminUnavailableError, KeycloakTargetNotEligibleError
from app.auth.schemas import CurrentUser
from app.courses import router as course_router
from app.courses.models import Course, Enrollment
from app.courses.service import DuplicateEnrollmentError, create_enrollment
from app.db.session import get_db_session
from app.main import app
from app.users.models import User

COURSE_TEST_DATABASE_URL = os.getenv("COURSE_TEST_DATABASE_URL")
if not COURSE_TEST_DATABASE_URL:
    pytestmark = pytest.mark.skip(
        reason="Set COURSE_TEST_DATABASE_URL to an isolated PostgreSQL test database."
    )


@pytest.fixture(scope="module")
def enrollment_test_database():
    if not COURSE_TEST_DATABASE_URL:
        pytest.skip("Set COURSE_TEST_DATABASE_URL to an isolated PostgreSQL test database.")
    parsed = urlsplit(COURSE_TEST_DATABASE_URL)
    database_name = unquote(parsed.path.lstrip("/")).lower()
    if "test" not in database_name or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("COURSE_TEST_DATABASE_URL must target a loopback PostgreSQL database whose name includes 'test'.")
    engine = create_async_engine(COURSE_TEST_DATABASE_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def verify_target():
        from sqlalchemy import text

        async with engine.connect() as connection:
            actual = (await connection.execute(text("select current_database()"))).scalar_one()
            if actual != database_name:
                raise AssertionError("Configured test database name does not match the connected database.")
            await connection.execute(text("select 1"))

    asyncio.run(verify_target())
    yield SimpleNamespace(engine=engine, sessions=sessions)
    asyncio.run(engine.dispose())


@pytest.fixture
def enrollment_scenario(enrollment_test_database):
    suffix = uuid4().hex
    user_ids = {name: uuid4() for name in ("teacher", "other_teacher", "admin", "student", "non_student")}
    course_ids = {name: uuid4() for name in ("owned", "other")}
    users = [
        User(
            id=user_ids[name],
            keycloak_sub=f"enrollment-{name}-{suffix}",
            display_name=f"{name} display",
        )
        for name in user_ids
    ]
    courses = [
        Course(
            id=course_ids[name],
            code=f"ENR-{name[:3].upper()}-{suffix[:8]}",
            term="2026-Fall",
            title=f"{name} course",
            owner_user_id=user_ids["teacher" if name == "owned" else "other_teacher"],
        )
        for name in course_ids
    ]

    async def seed():
        async with enrollment_test_database.sessions() as session, session.begin():
            session.add_all(users + courses)

    asyncio.run(seed())
    identities = {
        name: CurrentUser(
            sub=f"enrollment-{name}-{suffix}",
            username=f"{name}-username",
            roles=frozenset({"teacher" if name in {"teacher", "other_teacher"} else name}),
        )
        for name in ("teacher", "other_teacher", "admin", "student")
    }
    identities["admin"] = identities["admin"].model_copy(update={"roles": frozenset({"admin"})})

    @contextmanager
    def api_as(identity, verifier=None):
        previous = app.dependency_overrides.copy()

        async def override_session():
            async with enrollment_test_database.sessions() as session:
                yield session

        async def allow_student(_sub):
            return None

        app.dependency_overrides[get_db_session] = override_session
        app.dependency_overrides[current_user] = lambda: identity
        app.dependency_overrides[course_router.get_student_verifier] = lambda: verifier or allow_student
        try:
            with TestClient(app) as client:
                yield client
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)

    scenario = SimpleNamespace(
        suffix=suffix,
        user_ids=user_ids,
        course_ids=course_ids,
        identities=identities,
        api_as=api_as,
        database=enrollment_test_database,
    )
    yield scenario

    async def cleanup():
        async with enrollment_test_database.sessions() as session, session.begin():
            await session.execute(
                delete(Enrollment).where(
                    Enrollment.user_id.in_(list(user_ids.values()))
                    | Enrollment.course_id.in_(list(course_ids.values()))
                )
            )
            await session.execute(delete(Course).where(Course.id.in_(list(course_ids.values()))))
            await session.execute(delete(User).where(User.id.in_(list(user_ids.values()))))

    asyncio.run(cleanup())


def test_teacher_enrolls_student_lists_minimal_roster_and_duplicate_conflicts(enrollment_scenario):
    scenario = enrollment_scenario
    body = {"student_user_id": str(scenario.user_ids["student"])}
    with scenario.api_as(scenario.identities["teacher"]) as client:
        created = client.post(f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments", json=body)
        duplicate = client.post(f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments", json=body)
        roster = client.get(f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments")
    assert created.status_code == 201, created.json()
    assert created.json()["student_user_id"] == str(scenario.user_ids["student"])
    assert duplicate.status_code == 409
    assert roster.status_code == 200
    assert roster.json()["total"] == 1
    student = roster.json()["items"][0]
    assert student["student_user_id"] == str(scenario.user_ids["student"])
    assert student["display_name"] == "student display"
    assert "keycloak_sub" not in student and "email" not in student


def test_non_owner_teacher_cannot_enumerate_target_or_read_roster(enrollment_scenario):
    scenario = enrollment_scenario
    called = []

    async def verifier(sub):
        called.append(sub)

    with scenario.api_as(scenario.identities["other_teacher"], verifier) as client:
        enroll = client.post(
            f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments",
            json={"student_user_id": str(scenario.user_ids["student"])},
        )
        roster = client.get(f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments")
        missing = client.get(f"/api/v1/courses/{uuid4()}/enrollments")
    assert enroll.status_code == roster.status_code == missing.status_code == 404
    assert enroll.json() == roster.json() == missing.json() == {"detail": "Course not found."}
    assert called == []


def test_admin_can_manage_enrollments_in_any_course(enrollment_scenario):
    scenario = enrollment_scenario
    path = f"/api/v1/courses/{scenario.course_ids['other']}/enrollments"
    with scenario.api_as(scenario.identities["admin"]) as client:
        created = client.post(path, json={"student_user_id": str(scenario.user_ids["student"])})
        listed = client.get(path)
        removed = client.delete(f"{path}/{scenario.user_ids['student']}")
    assert created.status_code == 201
    assert listed.status_code == 200 and listed.json()["total"] == 1
    assert removed.status_code == 204


def test_student_cannot_mutate_or_view_roster_and_missing_token_is_401(enrollment_scenario):
    scenario = enrollment_scenario
    path = f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments"
    with scenario.api_as(scenario.identities["student"]) as client:
        created = client.post(path, json={"student_user_id": str(scenario.user_ids["student"])})
        listed = client.get(path)
        removed = client.delete(f"{path}/{scenario.user_ids['student']}")
    assert created.status_code == listed.status_code == removed.status_code == 403

    async def override_session():
        async with scenario.database.sessions() as session:
            yield session

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_session
    try:
        with TestClient(app) as client:
            anonymous = client.get(path)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
    assert anonymous.status_code == 401


@pytest.mark.parametrize("failure, expected", [("disabled", 404), ("non_student", 404), ("unavailable", 503)])
def test_keycloak_failures_are_closed_without_enrollment(enrollment_scenario, failure, expected):
    scenario = enrollment_scenario
    if failure == "unavailable":
        async def verifier(_sub):
            raise KeycloakAdminUnavailableError
    else:
        async def verifier(_sub):
            raise KeycloakTargetNotEligibleError

    with scenario.api_as(scenario.identities["teacher"], verifier) as client:
        response = client.post(
            f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments",
            json={"student_user_id": str(scenario.user_ids['student'])},
        )
    assert response.status_code == expected

    async def count_enrollments():
        async with scenario.database.sessions() as session:
            return await session.scalar(
                select(func.count()).select_from(Enrollment).where(
                    Enrollment.course_id == scenario.course_ids["owned"],
                    Enrollment.user_id == scenario.user_ids["student"],
                )
            )

    assert asyncio.run(count_enrollments()) == 0


def test_missing_course_profile_and_invalid_payload(enrollment_scenario):
    scenario = enrollment_scenario
    with scenario.api_as(scenario.identities["admin"]) as client:
        missing_course = client.post(
            f"/api/v1/courses/{uuid4()}/enrollments",
            json={"student_user_id": str(scenario.user_ids['student'])},
        )
        missing_profile = client.post(
            f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments",
            json={"student_user_id": str(uuid4())},
        )
        invalid = client.post(
            f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments",
            json={"student_user_id": str(scenario.user_ids['student']), "role": "student"},
        )
        invalid_id = client.post(
            f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments",
            json={"student_user_id": "not-a-uuid"},
        )
    assert missing_course.status_code == missing_profile.status_code == 404
    assert invalid.status_code == invalid_id.status_code == 422


def test_teacher_removal_and_missing_enrollment(enrollment_scenario):
    scenario = enrollment_scenario
    path = f"/api/v1/courses/{scenario.course_ids['owned']}/enrollments"
    with scenario.api_as(scenario.identities["teacher"]) as client:
        created = client.post(path, json={"student_user_id": str(scenario.user_ids['student'])})
        removed = client.delete(f"{path}/{scenario.user_ids['student']}")
        repeated = client.delete(f"{path}/{scenario.user_ids['student']}")
    assert created.status_code == 201
    assert removed.status_code == 204
    assert repeated.status_code == 404


def test_concurrent_duplicate_enrollments_create_one_row_and_keep_sessions_usable(enrollment_scenario):
    scenario = enrollment_scenario

    async def verify(_sub):
        return None

    async def attempt():
        async with scenario.database.sessions() as session:
            try:
                enrollment = await create_enrollment(
                    session,
                    course_id=scenario.course_ids["owned"],
                    student_user_id=scenario.user_ids["student"],
                    identity=scenario.identities["teacher"],
                    owner_user_id=scenario.user_ids["teacher"],
                    verify_student=verify,
                )
                return enrollment.id
            except DuplicateEnrollmentError:
                return "duplicate"

    async def race():
        return await asyncio.gather(attempt(), attempt())

    results = asyncio.run(race())
    assert sum(result == "duplicate" for result in results) == 1
    assert sum(isinstance(result, UUID) for result in results) == 1

    async def verify_count_and_cleanup():
        async with scenario.database.sessions() as session:
            count = await session.scalar(
                select(func.count()).select_from(Enrollment).where(
                    Enrollment.course_id == scenario.course_ids["owned"],
                    Enrollment.user_id == scenario.user_ids["student"],
                )
            )
            assert count == 1
        async with scenario.database.sessions() as session, session.begin():
            await session.execute(
                delete(Enrollment).where(
                    Enrollment.course_id == scenario.course_ids["owned"],
                    Enrollment.user_id == scenario.user_ids["student"],
                )
            )

    asyncio.run(verify_count_and_cleanup())

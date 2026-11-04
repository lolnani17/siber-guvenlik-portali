import asyncio
import os
from contextlib import contextmanager
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.courses.models import Course, Enrollment
from app.courses.schemas import CourseCreate, CourseUpdate
from app.courses.service import DuplicateCourseError, create_course
from app.db.session import get_db_session
from app.main import app
from app.users.models import User

COURSE_TEST_DATABASE_URL = os.getenv("COURSE_TEST_DATABASE_URL")
if not COURSE_TEST_DATABASE_URL:
    pytestmark = pytest.mark.skip(reason="Set COURSE_TEST_DATABASE_URL to an isolated PostgreSQL test database.")


@pytest.fixture(scope="module")
def test_database():
    if not COURSE_TEST_DATABASE_URL:
        pytest.skip("Set COURSE_TEST_DATABASE_URL to an isolated PostgreSQL test database.")

    parsed = urlsplit(COURSE_TEST_DATABASE_URL)
    database_name = unquote(parsed.path.lstrip("/")).lower()
    if "test" not in database_name or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("COURSE_TEST_DATABASE_URL must target a loopback PostgreSQL database whose name includes 'test'.")

    engine = create_async_engine(COURSE_TEST_DATABASE_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def verify_target() -> None:
        from sqlalchemy import text

        async with engine.connect() as connection:
            actual_name = (await connection.execute(text("select current_database()"))).scalar_one()
            if actual_name != database_name:
                raise AssertionError("Configured test database name does not match the connected database.")
            await connection.execute(text("select 1"))

    asyncio.run(verify_target())
    yield SimpleNamespace(engine=engine, sessions=sessions)
    asyncio.run(engine.dispose())


@pytest.fixture
def scenario(test_database):
    user_ids = {name: uuid4() for name in ("teacher", "other_teacher", "student", "empty_student", "admin")}
    course_ids = {name: uuid4() for name in ("owned", "other", "not_enrolled")}
    key_suffix = uuid4().hex
    users = [
        User(
            id=user_id,
            keycloak_sub=f"course-test-{name}-{key_suffix}",
            display_name=f"{name} course test",
        )
        for name, user_id in user_ids.items()
    ]
    courses = [
        Course(
            id=course_ids["owned"],
            code=f"OWN-{key_suffix[:8]}",
            term="2026-Fall",
            title="Owned course",
            owner_user_id=user_ids["teacher"],
        ),
        Course(
            id=course_ids["other"],
            code=f"OTH-{key_suffix[:8]}",
            term="2026-Fall",
            title="Other teacher course",
            owner_user_id=user_ids["other_teacher"],
        ),
        Course(
            id=course_ids["not_enrolled"],
            code=f"NOE-{key_suffix[:8]}",
            term="2026-Fall",
            title="Not enrolled course",
            owner_user_id=user_ids["other_teacher"],
        ),
    ]

    async def seed() -> None:
        async with test_database.sessions() as session, session.begin():
            session.add_all(users + courses)
            session.add(
                Enrollment(user_id=user_ids["student"], course_id=course_ids["owned"])
            )
            session.add(
                Enrollment(user_id=user_ids["teacher"], course_id=course_ids["owned"])
            )

    asyncio.run(seed())
    identities = {
        name: CurrentUser(
            sub=f"course-test-{name}-{key_suffix}",
            username=f"{name}-test",
            roles=frozenset({role}),
        )
        for name, role in (
            ("teacher", "teacher"),
            ("other_teacher", "teacher"),
            ("student", "student"),
            ("empty_student", "student"),
            ("admin", "admin"),
        )
    }

    def identity_with_roles(name: str, *roles: str) -> CurrentUser:
        identity = identities[name]
        return identity.model_copy(update={"roles": frozenset(roles)})

    @contextmanager
    def api_as(identity: CurrentUser):
        previous = app.dependency_overrides.copy()

        async def override_session():
            async with test_database.sessions() as session:
                yield session

        app.dependency_overrides[get_db_session] = override_session
        app.dependency_overrides[current_user] = lambda: identity
        try:
            with TestClient(app) as client:
                yield client
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)

    yield SimpleNamespace(
        user_ids=user_ids,
        course_ids=course_ids,
        key_suffix=key_suffix,
        identities=identities,
        identity_with_roles=identity_with_roles,
        api_as=api_as,
        database=test_database,
    )

    async def cleanup() -> None:
        async with test_database.sessions() as session, session.begin():
            await session.execute(
                delete(Enrollment).where(
                    or_(
                        Enrollment.user_id.in_(list(user_ids.values())),
                        Enrollment.course_id.in_(list(course_ids.values())),
                    )
                )
            )
            await session.execute(delete(Course).where(Course.id.in_(list(course_ids.values()))))
            await session.execute(
                delete(Course).where(Course.owner_user_id.in_(list(user_ids.values())))
            )
            await session.execute(delete(User).where(User.id.in_(list(user_ids.values()))))

    asyncio.run(cleanup())


def test_student_lists_only_enrolled_courses_and_empty_list(scenario):
    with scenario.api_as(scenario.identities["student"]) as client:
        response = client.get("/api/v1/courses/enrolled")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [str(scenario.course_ids["owned"])]
    assert response.json()["total"] == 1

    with scenario.api_as(scenario.identities["empty_student"]) as client:
        empty_response = client.get("/api/v1/courses/enrolled")
    assert empty_response.status_code == 200
    assert empty_response.json()["items"] == []
    assert empty_response.json()["total"] == 0


def test_teacher_lists_only_owned_courses_and_admin_lists_all(scenario):
    with scenario.api_as(scenario.identities["teacher"]) as client:
        teacher_response = client.get("/api/v1/courses/managed")
    assert teacher_response.status_code == 200
    assert [item["id"] for item in teacher_response.json()["items"]] == [str(scenario.course_ids["owned"])]

    with scenario.api_as(scenario.identities["admin"]) as client:
        admin_response = client.get("/api/v1/courses/managed")
    assert admin_response.status_code == 200
    listed_ids = {item["id"] for item in admin_response.json()["items"]}
    assert {str(course_id) for course_id in scenario.course_ids.values()} <= listed_ids
    assert admin_response.json()["total"] == len(listed_ids)


def test_student_teacher_multi_role_can_use_both_lists(scenario):
    identity = scenario.identity_with_roles("teacher", "student", "teacher")
    with scenario.api_as(identity) as client:
        enrolled = client.get("/api/v1/courses/enrolled")
        managed = client.get("/api/v1/courses/managed")

    assert enrolled.status_code == 200
    assert managed.status_code == 200
    assert enrolled.json()["items"][0]["id"] == str(scenario.course_ids["owned"])
    assert managed.json()["items"][0]["id"] == str(scenario.course_ids["owned"])


def test_teacher_create_assigns_owner_on_server(scenario):
    identity = scenario.identities["teacher"]
    payload = {"code": f"NEW-{scenario.key_suffix[:8]}", "term": "2026-Fall", "title": "New course"}
    with scenario.api_as(identity) as client:
        response = client.post("/api/v1/courses", json=payload)

    assert response.status_code == 201
    assert "owner_user_id" not in response.json()
    course_id = UUID(response.json()["id"])

    async def read_owner():
        async with scenario.database.sessions() as session:
            return await session.scalar(select(Course.owner_user_id).where(Course.id == course_id))

    assert asyncio.run(read_owner()) == scenario.user_ids["teacher"]

    async def cleanup_created_course():
        async with scenario.database.sessions() as session, session.begin():
            await session.execute(delete(Course).where(Course.id == course_id))

    asyncio.run(cleanup_created_course())


def test_admin_can_create_course_and_owns_it_as_creator(scenario):
    payload = {"code": f"ADM-{scenario.key_suffix[:8]}", "term": "2026-Fall", "title": "Admin course"}
    with scenario.api_as(scenario.identities["admin"]) as client:
        response = client.post("/api/v1/courses", json=payload)
    assert response.status_code == 201
    course_id = UUID(response.json()["id"])

    async def read_owner():
        async with scenario.database.sessions() as session:
            return await session.scalar(select(Course.owner_user_id).where(Course.id == course_id))

    assert asyncio.run(read_owner()) == scenario.user_ids["admin"]

    with scenario.api_as(scenario.identities["teacher"]) as client:
        teacher_read = client.get(f"/api/v1/courses/{course_id}")
        teacher_update = client.patch(
            f"/api/v1/courses/{course_id}", json={"title": "Teacher cannot take over"}
        )
    assert teacher_read.status_code == teacher_update.status_code == 404


def test_student_cannot_create_or_update_course(scenario):
    with scenario.api_as(scenario.identities["student"]) as client:
        created = client.post(
            "/api/v1/courses",
            json={"code": "STUDENT", "term": "2026-Fall", "title": "Forbidden"},
        )
        updated = client.patch(
            f"/api/v1/courses/{scenario.course_ids['owned']}",
            json={"title": "Forbidden update"},
        )
    assert created.status_code == 403
    assert updated.status_code == 403


def test_non_owner_teacher_cannot_read_or_update_course(scenario):
    with scenario.api_as(scenario.identities["other_teacher"]) as client:
        read = client.get(f"/api/v1/courses/{scenario.course_ids['owned']}")
        update = client.patch(
            f"/api/v1/courses/{scenario.course_ids['owned']}",
            json={"title": "Not allowed"},
        )
        missing = client.get(f"/api/v1/courses/{uuid4()}")

    assert read.status_code == update.status_code == missing.status_code == 404
    assert read.json() == update.json() == missing.json() == {"detail": "Course not found."}


def test_student_can_read_only_enrolled_course(scenario):
    with scenario.api_as(scenario.identities["student"]) as client:
        enrolled = client.get(f"/api/v1/courses/{scenario.course_ids['owned']}")
        not_enrolled = client.get(f"/api/v1/courses/{scenario.course_ids['not_enrolled']}")
    assert enrolled.status_code == 200
    assert not_enrolled.status_code == 404
    assert not_enrolled.json() == {"detail": "Course not found."}


def test_admin_can_read_and_update_any_course(scenario):
    with scenario.api_as(scenario.identities["admin"]) as client:
        read = client.get(f"/api/v1/courses/{scenario.course_ids['owned']}")
        update = client.patch(
            f"/api/v1/courses/{scenario.course_ids['owned']}",
            json={"title": "Admin updated"},
        )
    assert read.status_code == 200
    assert update.status_code == 200
    assert update.json()["title"] == "Admin updated"


def test_invalid_and_missing_course_ids_return_422_and_404(scenario):
    with scenario.api_as(scenario.identities["admin"]) as client:
        invalid = client.get("/api/v1/courses/not-a-uuid")
        missing = client.get(f"/api/v1/courses/{uuid4()}")
    assert invalid.status_code == 422
    assert missing.status_code == 404


def test_course_endpoints_require_authentication(test_database):
    async def override_session():
        async with test_database.sessions() as session:
            yield session

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_db_session] = override_session
    try:
        with TestClient(app) as client:
            response = client.get("/api/v1/courses/enrolled")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
    assert response.status_code == 401


@pytest.mark.parametrize(
    "query, expected_status",
    [
        ("limit=0", 422),
        ("limit=101", 422),
        ("offset=-1", 422),
        ("offset=1000001", 422),
        ("limit=10&offset=2", 200),
    ],
)
def test_list_pagination_validation(scenario, query, expected_status):
    with scenario.api_as(scenario.identities["student"]) as client:
        response = client.get(f"/api/v1/courses/enrolled?{query}")
    assert response.status_code == expected_status


@pytest.mark.parametrize(
    "extra_field",
    ["owner_user_id", "role", "unrecognized"],
)
def test_create_rejects_client_owned_or_unknown_fields(scenario, extra_field):
    payload = {"code": f"BAD-{scenario.key_suffix[:8]}", "term": "2026-Fall", "title": "Bad"}
    payload[extra_field] = str(scenario.user_ids["other_teacher"])
    with scenario.api_as(scenario.identities["teacher"]) as client:
        response = client.post("/api/v1/courses", json=payload)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"code": "", "term": "2026-Fall", "title": "Invalid"},
        {"code": "X" * 51, "term": "2026-Fall", "title": "Invalid"},
        {"code": "SEC", "term": "2026-Fall", "title": " "},
    ],
)
def test_create_rejects_invalid_values(scenario, payload):
    with scenario.api_as(scenario.identities["teacher"]) as client:
        response = client.post("/api/v1/courses", json=payload)
    assert response.status_code == 422


def test_update_rejects_owner_role_null_and_empty_payload(scenario):
    with scenario.api_as(scenario.identities["teacher"]) as client:
        owner = client.patch(
            f"/api/v1/courses/{scenario.course_ids['owned']}",
            json={"owner_user_id": str(scenario.user_ids["other_teacher"])},
        )
        role = client.patch(
            f"/api/v1/courses/{scenario.course_ids['owned']}", json={"role": "admin"}
        )
        null_title = client.patch(
            f"/api/v1/courses/{scenario.course_ids['owned']}", json={"title": None}
        )
        empty = client.patch(f"/api/v1/courses/{scenario.course_ids['owned']}", json={})
    assert owner.status_code == role.status_code == null_title.status_code == empty.status_code == 422


def test_duplicate_create_and_update_return_409_and_session_recovers(scenario):
    with scenario.api_as(scenario.identities["admin"]) as client:
        duplicate_create = client.post(
            "/api/v1/courses",
            json={
                "code": f"OWN-{scenario.key_suffix[:8]}",
                "term": "2026-Fall",
                "title": "Duplicate",
            },
        )
        duplicate_update = client.patch(
            f"/api/v1/courses/{scenario.course_ids['other']}",
            json={
                "code": f"OWN-{scenario.key_suffix[:8]}",
                "term": "2026-Fall",
            },
        )
        follow_up = client.get("/api/v1/courses/managed")
    assert duplicate_create.status_code == duplicate_update.status_code == 409
    assert follow_up.status_code == 200


def test_concurrent_duplicate_creates_leave_one_course_and_healthy_sessions(scenario):
    code = f"RACE-{scenario.key_suffix[:8]}"
    payload = CourseCreate(code=code, term="2026-Fall", title="Race course")
    owner_id = scenario.user_ids["teacher"]

    async def run_race():
        async def attempt():
            async with scenario.database.sessions() as session:
                try:
                    await create_course(session, owner_user_id=owner_id, payload=payload)
                    return "created"
                except DuplicateCourseError:
                    return "duplicate"

        return await asyncio.gather(attempt(), attempt())

    results = asyncio.run(run_race())
    assert sorted(results) == ["created", "duplicate"]

    async def verify_and_cleanup():
        async with scenario.database.sessions() as session:
            count = await session.scalar(
                select(func.count())
                .select_from(Course)
                .where(Course.code == code, Course.term == "2026-Fall")
            )
            assert count == 1
        async with scenario.database.sessions() as session, session.begin():
            await session.execute(
                delete(Course).where(Course.code == code, Course.term == "2026-Fall")
            )

    asyncio.run(verify_and_cleanup())

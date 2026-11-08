"""The demo seed on an isolated database: complete, repeatable, and careful with sources."""

import importlib.util
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.content.models import Document
from app.courses.models import Course, Enrollment
from app.users.models import User

TEST_DATABASE_URL = os.getenv("COURSE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="Set COURSE_TEST_DATABASE_URL to an isolated test database."
)


def _load_script():
    # scripts/ is not a package, and the script runs from the command line.
    path = Path(__file__).resolve().parents[1] / "scripts" / "seed_demo_course.py"
    spec = importlib.util.spec_from_file_location("seed_demo_course", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _document(course_id, title) -> Document:
    return Document(
        course_id=course_id, title=title, source_type="pdf", sha256=uuid4().hex,
        page_count=1, embedding_model="test/fake-embed",
    )


@pytest.mark.anyio
async def test_seed_is_repeatable_attaches_only_named_documents_and_refuses_foreign_courses():
    parsed = urlsplit(TEST_DATABASE_URL)
    if "test" not in unquote(parsed.path).lower() or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("COURSE_TEST_DATABASE_URL must be a loopback database whose name has 'test'.")
    script = _load_script()
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    suffix = uuid4().hex[:8]
    student_sub, teacher_sub = f"demo-s-{suffix}", f"demo-t-{suffix}"
    names = dict(code=f"DEMO-{suffix}", term="T", title="Demo")
    other_course = Course(code=f"OTHER-{suffix}", term="T", title="Baska ders")
    created_documents: list = []
    course_ids: list = []
    try:
        async with sessions() as session:
            session.add(other_course)
            await session.flush()
            elsewhere = _document(other_course.id, "Baska dersin belgesi")
            unassigned = _document(None, "Derssiz belge")
            session.add_all([elsewhere, unassigned])
            await session.commit()
            created_documents += [elsewhere.id, unassigned.id]
            unassigned_id, elsewhere_id = unassigned.id, elsewhere.id  # services expire objects
            other_course_id = other_course.id  # the services roll back, which expires objects
            course_ids.append(other_course_id)

            kept = await script.seed(session, student_sub=student_sub, teacher_sub=teacher_sub, **names)
            course_ids.append(kept.course_id)
            assert (kept.active_documents, kept.newly_attached) == (0, 0)
            await session.refresh(unassigned)
            assert unassigned.course_id is None  # nothing is attached unless named

            moved = await script.seed(
                session, student_sub=student_sub, teacher_sub=teacher_sub,
                attach_documents=(unassigned_id,), **names,
            )
            again = await script.seed(
                session, student_sub=student_sub, teacher_sub=teacher_sub,
                attach_documents=(unassigned_id,), **names,
            )
            assert (moved.newly_attached, again.newly_attached) == (1, 0)

            with pytest.raises(script.SeedError):  # another course's source stays where it is
                await script.seed(
                    session, student_sub=student_sub, teacher_sub=teacher_sub,
                    attach_documents=(elsewhere_id,), **names,
                )

            assert moved.course_id == kept.course_id == again.course_id
            await session.refresh(unassigned)
            await session.refresh(elsewhere)
            assert unassigned.course_id == kept.course_id
            assert elsewhere.course_id == other_course_id

            with pytest.raises(script.SeedError):  # a course of the same name owned by someone else
                await script.seed(
                    session, student_sub=student_sub, teacher_sub=f"intruder-{suffix}",
                    code=f"OTHER-{suffix}", term="T", title="x",
                )
            course = await session.get(Course, kept.course_id)
            teacher = await session.scalar(select(User).where(User.keycloak_sub == teacher_sub))
            student = await session.scalar(select(User).where(User.keycloak_sub == student_sub))
            assert course.owner_user_id == teacher.id
            enrollments = (await session.execute(select(Enrollment).where(
                Enrollment.course_id == kept.course_id
            ))).scalars().all()
            assert [e.user_id for e in enrollments] == [student.id]  # exactly once
    finally:
        async with sessions() as session:
            await session.execute(delete(Document).where(Document.id.in_(created_documents)))
            await session.execute(delete(Course).where(Course.id.in_(course_ids)))
            await session.execute(delete(User).where(User.keycloak_sub.in_(
                [student_sub, teacher_sub, f"intruder-{suffix}"]
            )))
            await session.commit()
        await engine.dispose()

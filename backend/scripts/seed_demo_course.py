"""Prepare the classroom demo course (idempotent).

Links the Keycloak demo accounts to portal profiles, creates the demo course owned by the
teacher and enrolls the student, through the same services the API uses. The tutor only searches
a student's own course, so sources must belong to it: ingest them with --course-id, or move an
existing course-less document with --attach-document <id>. Nothing is attached implicitly.

Usage (from backend/; scripts/demo.sh passes the subjects from Keycloak):
    python scripts/seed_demo_course.py --student-sub <sub> --teacher-sub <sub> [--attach-document <id>]
"""

import argparse
import asyncio
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select, update  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.auth.schemas import CurrentUser  # noqa: E402
from app.content.models import Document  # noqa: E402
from app.courses.models import Course, Enrollment  # noqa: E402
from app.courses.schemas import CourseCreate  # noqa: E402
from app.courses.service import create_course, create_enrollment  # noqa: E402
from app.db.session import SessionFactory, engine  # noqa: E402
from app.users.service import get_or_create_user  # noqa: E402

DEFAULT_CODE = "SG-DEMO"
DEFAULT_TERM = "2026-guz"
DEFAULT_TITLE = "Siber Güvenlik (demo)"


class SeedError(ValueError):
    pass


@dataclass(frozen=True)
class SeedResult:
    course_id: UUID
    active_documents: int
    newly_attached: int


async def _accept_demo_student(_keycloak_sub: str) -> None:
    """The subject comes straight from Keycloak's demo account, so its role is already known."""


async def seed(
    session: AsyncSession,
    *,
    student_sub: str,
    teacher_sub: str,
    code: str = DEFAULT_CODE,
    term: str = DEFAULT_TERM,
    title: str = DEFAULT_TITLE,
    attach_documents: tuple[UUID, ...] = (),
) -> SeedResult:
    teacher_identity = CurrentUser(sub=teacher_sub, roles=frozenset({"teacher"}))
    teacher = await get_or_create_user(session, teacher_identity)
    student = await get_or_create_user(
        session, CurrentUser(sub=student_sub, roles=frozenset({"student"}))
    )

    course = await session.scalar(select(Course).where(Course.code == code, Course.term == term))
    if course is not None and course.owner_user_id != teacher.id:
        # Never enroll the demo student in, or move sources into, a course someone else owns.
        raise SeedError(f"Course {code} {term} exists and belongs to another teacher.")
    if course is None:
        course = await create_course(
            session,
            owner_user_id=teacher.id,
            payload=CourseCreate(code=code, term=term, title=title),
        )
    course_id = course.id

    enrolled = await session.scalar(
        select(Enrollment.id).where(
            Enrollment.user_id == student.id, Enrollment.course_id == course_id
        )
    )
    if enrolled is None:
        await create_enrollment(
            session,
            course_id=course_id,
            student_user_id=student.id,
            identity=teacher_identity,
            owner_user_id=course.owner_user_id,
            verify_student=_accept_demo_student,
        )

    attached = 0
    for document_id in attach_documents:
        document_course = await session.scalar(
            select(Document.course_id).where(Document.id == document_id)
        )
        if document_course == course_id:
            continue
        if document_course is not None or not await session.scalar(
            select(func.count()).select_from(Document).where(Document.id == document_id)
        ):
            await session.rollback()
            raise SeedError(f"Document {document_id} is missing or belongs to another course.")
        await session.execute(
            update(Document).where(Document.id == document_id).values(course_id=course_id)
        )
        attached += 1
    active = await session.scalar(
        select(func.count()).select_from(Document).where(
            Document.course_id == course_id, Document.is_active
        )
    )
    await session.commit()
    return SeedResult(course_id, active, attached)


async def _main(args: argparse.Namespace) -> None:
    try:
        async with SessionFactory() as session:
            result = await seed(
                session,
                student_sub=args.student_sub,
                teacher_sub=args.teacher_sub,
                code=args.code,
                term=args.term,
                title=args.title,
                attach_documents=tuple(args.attach_document),
            )
    except SeedError as exc:
        raise SystemExit(f"seed_demo_course: {exc}") from exc
    finally:
        await engine.dispose()
    print(f"course_id={result.course_id}")
    print(f"course {args.code} {args.term}: {result.active_documents} active documents "
          f"({result.newly_attached} newly attached), student enrolled")
    if result.active_documents == 0:
        print("No sources yet, so every answer will be 'bulamadım'. Add one with:\n"
              f'  cd backend && .venv/bin/python scripts/ingest_pdf.py book.pdf --title "..." '
              f"--course-id {result.course_id}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--student-sub", required=True)
    parser.add_argument("--teacher-sub", required=True)
    parser.add_argument("--code", default=DEFAULT_CODE)
    parser.add_argument("--term", default=DEFAULT_TERM)
    parser.add_argument("--title", default=DEFAULT_TITLE)
    parser.add_argument("--attach-document", type=UUID, action="append", default=[],
                        help="a course-less document to move into the demo course (repeatable)")
    asyncio.run(_main(parser.parse_args()))

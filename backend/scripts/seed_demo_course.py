"""Prepare the classroom demo course (idempotent).

Links the Keycloak demo accounts to portal profiles, creates the demo course owned by the
teacher, enrolls the student, and attaches every ingested document that has no course yet.
The tutor API only searches documents of the student's course, so without this step every
question would get the "bulamadım" answer.

Usage (from backend/; scripts/demo.sh passes the subjects from Keycloak):
    python scripts/seed_demo_course.py --student-sub <sub> --teacher-sub <sub>
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, update  # noqa: E402

from app.content.models import Document  # noqa: E402
from app.courses.models import Course, Enrollment  # noqa: E402
from app.db.session import SessionFactory, engine  # noqa: E402
from app.users.models import User  # noqa: E402


async def _profile(session, sub: str, name: str) -> User:
    user = (await session.execute(select(User).where(User.keycloak_sub == sub))).scalar_one_or_none()
    if user is None:
        user = User(keycloak_sub=sub, display_name=name)
        session.add(user)
        await session.flush()
    return user


async def seed(args: argparse.Namespace) -> None:
    async with SessionFactory() as session:
        teacher = await _profile(session, args.teacher_sub, "Hoca (demo)")
        student = await _profile(session, args.student_sub, "Öğrenci (demo)")

        course = (
            await session.execute(
                select(Course).where(Course.code == args.code, Course.term == args.term)
            )
        ).scalar_one_or_none()
        if course is None:
            course = Course(code=args.code, term=args.term, title=args.title, owner_user_id=teacher.id)
            session.add(course)
            await session.flush()

        enrolled = await session.execute(
            select(Enrollment).where(
                Enrollment.user_id == student.id, Enrollment.course_id == course.id
            )
        )
        if enrolled.scalar_one_or_none() is None:
            session.add(Enrollment(user_id=student.id, course_id=course.id))

        attached = await session.execute(
            update(Document).where(Document.course_id.is_(None)).values(course_id=course.id)
        )
        await session.commit()
        total = len((await session.execute(
            select(Document.id).where(Document.course_id == course.id, Document.is_active)
        )).all())
    await engine.dispose()
    print(f"course {course.code} {course.term}: {total} active documents "
          f"({attached.rowcount} newly attached), student enrolled")
    if total == 0:
        print("No sources yet: python scripts/ingest_pdf.py book.pdf --title ... "
              f"--course-id {course.id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--student-sub", required=True)
    parser.add_argument("--teacher-sub", required=True)
    parser.add_argument("--code", default="SG-DEMO")
    parser.add_argument("--term", default="2026-guz")
    parser.add_argument("--title", default="Siber Güvenlik (demo)")
    asyncio.run(seed(parser.parse_args()))


if __name__ == "__main__":
    main()

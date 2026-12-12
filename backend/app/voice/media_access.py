"""Authorize the private media identity against the current course and enrollment."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.courses.service import has_enrolled_student_in_owned_course
from app.voice.consent import MediaIdentity


async def can_use_media(
    session: AsyncSession, media: MediaIdentity, *, course_id: UUID | None, student_sub: str
) -> bool:
    return course_id == media.course_id and await has_enrolled_student_in_owned_course(
        session, course_id=media.course_id, owner_user_id=media.teacher_user_id,
        student_sub=student_sub,
    )

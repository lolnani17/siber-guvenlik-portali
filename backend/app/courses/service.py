from collections.abc import Awaitable, Callable, Sequence
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import CurrentUser
from app.courses.models import Course, Enrollment
from app.courses.schemas import CourseCreate, CourseUpdate
from app.users.models import User

COURSE_UNIQUE_CONSTRAINT = "uq_courses_code_term"


class CourseNotFoundError(Exception):
    pass


class CourseForbiddenError(Exception):
    pass


class DuplicateCourseError(Exception):
    pass


class EnrollmentCourseNotFoundError(Exception):
    pass


class EnrollmentStudentNotFoundError(Exception):
    pass


class DuplicateEnrollmentError(Exception):
    pass


ENROLLMENT_UNIQUE_CONSTRAINT = "uq_enrollments_user_course"


def _is_duplicate_course_code(exc: IntegrityError) -> bool:
    original: BaseException | None = exc.orig
    while original is not None:
        diagnostic = getattr(original, "diag", None)
        constraint_name = getattr(original, "constraint_name", None) or getattr(
            diagnostic, "constraint_name", None
        )
        if constraint_name == COURSE_UNIQUE_CONSTRAINT:
            return True
        original = original.__cause__
    return False


async def create_course(
    session: AsyncSession,
    *,
    owner_user_id: UUID,
    payload: CourseCreate,
) -> Course:
    statement = (
        insert(Course)
        .values(
            owner_user_id=owner_user_id,
            code=payload.code,
            term=payload.term,
            title=payload.title,
        )
        .on_conflict_do_nothing(constraint=COURSE_UNIQUE_CONSTRAINT)
        .returning(Course)
    )
    result = await session.execute(statement)
    course = result.scalar_one_or_none()
    if course is None:
        await session.rollback()
        raise DuplicateCourseError

    await session.commit()
    return course


async def list_managed_courses(
    session: AsyncSession,
    *,
    identity: CurrentUser,
    owner_user_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[Sequence[Course], int]:
    statement = select(Course)
    count_statement = select(func.count()).select_from(Course)
    if "admin" not in identity.roles:
        if "teacher" not in identity.roles or owner_user_id is None:
            raise CourseForbiddenError
        statement = statement.where(Course.owner_user_id == owner_user_id)
        count_statement = count_statement.where(Course.owner_user_id == owner_user_id)

    total = (await session.execute(count_statement)).scalar_one()
    result = await session.execute(
        statement.order_by(Course.code, Course.term, Course.id).limit(limit).offset(offset)
    )
    return result.scalars().all(), total


async def list_enrolled_courses(
    session: AsyncSession,
    *,
    user_id: UUID,
    limit: int,
    offset: int,
) -> tuple[Sequence[Course], int]:
    base_query = select(Course).join(Enrollment, Enrollment.course_id == Course.id).where(
        Enrollment.user_id == user_id
    )
    total_statement = (
        select(func.count())
        .select_from(Enrollment)
        .where(Enrollment.user_id == user_id)
    )
    total = (await session.execute(total_statement)).scalar_one()
    result = await session.execute(
        base_query.order_by(Course.code, Course.term, Course.id).limit(limit).offset(offset)
    )
    return result.scalars().all(), total


async def get_course(
    session: AsyncSession,
    *,
    course_id: UUID,
    identity: CurrentUser,
    user_id: UUID | None,
) -> Course:
    if "admin" in identity.roles:
        statement = select(Course).where(Course.id == course_id)
    else:
        access_conditions = []
        if "teacher" in identity.roles and user_id is not None:
            access_conditions.append(Course.owner_user_id == user_id)
        if "student" in identity.roles and user_id is not None:
            access_conditions.append(
                select(Enrollment.id)
                .where(
                    and_(Enrollment.course_id == Course.id, Enrollment.user_id == user_id)
                )
                .exists()
            )
        if not access_conditions:
            raise CourseForbiddenError
        statement = select(Course).where(Course.id == course_id, or_(*access_conditions))

    course = (await session.execute(statement)).scalar_one_or_none()
    if course is None:
        raise CourseNotFoundError
    return course


async def update_course(
    session: AsyncSession,
    *,
    course_id: UUID,
    identity: CurrentUser,
    user_id: UUID | None,
    payload: CourseUpdate,
) -> Course:
    if "admin" not in identity.roles and "teacher" not in identity.roles:
        raise CourseForbiddenError

    statement = select(Course).where(Course.id == course_id)
    if "admin" not in identity.roles:
        if user_id is None:
            raise CourseForbiddenError
        statement = statement.where(Course.owner_user_id == user_id)

    course = (await session.execute(statement)).scalar_one_or_none()
    if course is None:
        raise CourseNotFoundError

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(course, field, value)

    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if _is_duplicate_course_code(exc):
            raise DuplicateCourseError from exc
        raise
    await session.refresh(course)
    return course


async def _get_manageable_course(
    session: AsyncSession,
    *,
    course_id: UUID,
    identity: CurrentUser,
    owner_user_id: UUID | None,
) -> Course:
    statement = select(Course).where(Course.id == course_id)
    if "admin" not in identity.roles:
        if "teacher" not in identity.roles or owner_user_id is None:
            raise EnrollmentCourseNotFoundError
        statement = statement.where(Course.owner_user_id == owner_user_id)
    course = (await session.execute(statement)).scalar_one_or_none()
    if course is None:
        raise EnrollmentCourseNotFoundError
    return course


async def create_enrollment(
    session: AsyncSession,
    *,
    course_id: UUID,
    student_user_id: UUID,
    identity: CurrentUser,
    owner_user_id: UUID | None,
    verify_student: Callable[[str], Awaitable[None]],
) -> Enrollment:
    await _get_manageable_course(
        session,
        course_id=course_id,
        identity=identity,
        owner_user_id=owner_user_id,
    )
    if "admin" not in identity.roles and "teacher" not in identity.roles:
        raise CourseForbiddenError

    student = (
        await session.execute(
            select(User).where(User.id == student_user_id, User.keycloak_sub.is_not(None))
        )
    ).scalar_one_or_none()
    if student is None:
        raise EnrollmentStudentNotFoundError
    verified_student_id = student.id
    keycloak_sub = student.keycloak_sub
    await session.rollback()
    await verify_student(keycloak_sub)

    statement = (
        insert(Enrollment)
        .values(user_id=verified_student_id, course_id=course_id)
        .on_conflict_do_nothing(constraint=ENROLLMENT_UNIQUE_CONSTRAINT)
        .returning(Enrollment)
    )
    try:
        enrollment = (await session.execute(statement)).scalar_one_or_none()
        if enrollment is None:
            await session.rollback()
            raise DuplicateEnrollmentError
        await session.commit()
        return enrollment
    except IntegrityError as exc:
        await session.rollback()
        raise EnrollmentCourseNotFoundError from exc


async def list_course_students(
    session: AsyncSession,
    *,
    course_id: UUID,
    identity: CurrentUser,
    owner_user_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[Sequence[tuple[Enrollment, User]], int]:
    await _get_manageable_course(
        session,
        course_id=course_id,
        identity=identity,
        owner_user_id=owner_user_id,
    )
    if "admin" not in identity.roles and "teacher" not in identity.roles:
        raise CourseForbiddenError

    count = (
        await session.execute(
            select(func.count()).select_from(Enrollment).where(Enrollment.course_id == course_id)
        )
    ).scalar_one()
    result = await session.execute(
        select(Enrollment, User)
        .join(User, User.id == Enrollment.user_id)
        .where(Enrollment.course_id == course_id)
        .order_by(Enrollment.created_at, Enrollment.user_id)
        .limit(limit)
        .offset(offset)
    )
    return result.all(), count


async def has_enrolled_student_in_owned_course(
    session: AsyncSession, *, course_id: UUID, owner_user_id: UUID, student_sub: str
) -> bool:
    enrolled = await session.scalar(
        select(Course.id)
        .join(Enrollment, Enrollment.course_id == Course.id)
        .join(User, User.id == Enrollment.user_id)
        .where(
            Course.id == course_id,
            Course.owner_user_id == owner_user_id,
            User.keycloak_sub == student_sub,
        )
    )
    return enrolled is not None


async def get_teacher_owned_course(
    session: AsyncSession, *, course_id: UUID, owner_user_id: UUID
) -> Course:
    """Return a course only when the verified teacher profile owns it."""
    result = await session.execute(
        select(Course).where(
            Course.id == course_id,
            Course.owner_user_id == owner_user_id,
        )
    )
    course = result.scalar_one_or_none()
    if course is None:
        raise CourseNotFoundError
    return course


async def delete_enrollment(
    session: AsyncSession,
    *,
    course_id: UUID,
    student_user_id: UUID,
    identity: CurrentUser,
    owner_user_id: UUID | None,
) -> None:
    await _get_manageable_course(
        session,
        course_id=course_id,
        identity=identity,
        owner_user_id=owner_user_id,
    )
    if "admin" not in identity.roles and "teacher" not in identity.roles:
        raise CourseForbiddenError

    statement = (
        delete(Enrollment)
        .where(Enrollment.course_id == course_id, Enrollment.user_id == student_user_id)
        .returning(Enrollment.id)
    )
    try:
        deleted = (await session.execute(statement)).scalar_one_or_none()
        if deleted is None:
            await session.rollback()
            raise EnrollmentStudentNotFoundError
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise

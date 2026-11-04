from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.courses import service
from app.courses.schemas import CourseCreate, CourseList, CourseRead, CourseUpdate
from app.db.session import get_db_session
from app.users.service import get_or_create_user

router = APIRouter(prefix="/courses", tags=["courses"])


def _require_role(identity: CurrentUser, *roles: str) -> None:
    if not identity.roles.intersection(roles):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role.")


async def _portal_user_id(session: AsyncSession, identity: CurrentUser) -> UUID:
    user = await get_or_create_user(session, identity)
    return user.id


def _raise_service_error(exc: Exception) -> None:
    if isinstance(exc, service.CourseNotFoundError):
        raise HTTPException(status_code=404, detail="Course not found.") from exc
    if isinstance(exc, service.CourseForbiddenError):
        raise HTTPException(status_code=403, detail="Insufficient role.") from exc
    if isinstance(exc, service.DuplicateCourseError):
        raise HTTPException(status_code=409, detail="A course with this code and term already exists.") from exc
    raise exc


@router.post("", response_model=CourseRead, status_code=status.HTTP_201_CREATED)
async def create_course(
    payload: CourseCreate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> CourseRead:
    _require_role(identity, "teacher", "admin")
    owner_user_id = await _portal_user_id(session, identity)
    try:
        course = await service.create_course(
            session,
            owner_user_id=owner_user_id,
            payload=payload,
        )
    except (service.CourseNotFoundError, service.CourseForbiddenError, service.DuplicateCourseError) as exc:
        _raise_service_error(exc)
    return CourseRead.model_validate(course)


@router.get("/managed", response_model=CourseList)
async def get_managed_courses(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> CourseList:
    _require_role(identity, "teacher", "admin")
    owner_user_id = None
    if "admin" not in identity.roles:
        owner_user_id = await _portal_user_id(session, identity)
    try:
        courses, total = await service.list_managed_courses(
            session,
            identity=identity,
            owner_user_id=owner_user_id,
            limit=limit,
            offset=offset,
        )
    except (service.CourseNotFoundError, service.CourseForbiddenError, service.DuplicateCourseError) as exc:
        _raise_service_error(exc)
    return CourseList(
        items=[CourseRead.model_validate(course) for course in courses],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/enrolled", response_model=CourseList)
async def get_enrolled_courses(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> CourseList:
    _require_role(identity, "student")
    user_id = await _portal_user_id(session, identity)
    courses, total = await service.list_enrolled_courses(
        session,
        user_id=user_id,
        limit=limit,
        offset=offset,
    )
    return CourseList(
        items=[CourseRead.model_validate(course) for course in courses],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{course_id}", response_model=CourseRead)
async def get_course(
    course_id: UUID,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> CourseRead:
    user_id = None
    if "admin" not in identity.roles and identity.roles.intersection({"teacher", "student"}):
        user_id = await _portal_user_id(session, identity)
    try:
        course = await service.get_course(
            session,
            course_id=course_id,
            identity=identity,
            user_id=user_id,
        )
    except (service.CourseNotFoundError, service.CourseForbiddenError, service.DuplicateCourseError) as exc:
        _raise_service_error(exc)
    return CourseRead.model_validate(course)


@router.patch("/{course_id}", response_model=CourseRead)
async def update_course(
    course_id: UUID,
    payload: CourseUpdate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> CourseRead:
    _require_role(identity, "teacher", "admin")
    user_id = None
    if "admin" not in identity.roles:
        user_id = await _portal_user_id(session, identity)
    try:
        course = await service.update_course(
            session,
            course_id=course_id,
            identity=identity,
            user_id=user_id,
            payload=payload,
        )
    except (service.CourseNotFoundError, service.CourseForbiddenError, service.DuplicateCourseError) as exc:
        _raise_service_error(exc)
    return CourseRead.model_validate(course)

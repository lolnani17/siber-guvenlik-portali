from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.db.session import get_db_session
from app.progress import service
from app.progress.schemas import StudentProgressRead, TeacherCourseProgressRead

router = APIRouter(tags=["progress"])


@router.get(
    "/courses/{course_id}/progress/me",
    response_model=StudentProgressRead,
    responses={
        401: {"description": "Missing or invalid access token."},
        403: {"description": "Student role required."},
        404: {"description": "Course or progress is not visible to caller."},
        422: {"description": "Invalid course UUID or pagination parameters."},
    },
)
async def get_my_progress(
    course_id: UUID,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> StudentProgressRead:
    try:
        return await service.get_my_course_progress(
            session, course_id=course_id, identity=identity, limit=limit, offset=offset
        )
    except service.ProgressForbidden as exc:
        raise HTTPException(status_code=403, detail="Student role required.") from exc
    except service.ProgressNotFound as exc:
        raise HTTPException(status_code=404, detail="Progress resource not found.") from exc


@router.get(
    "/courses/{course_id}/progress",
    response_model=TeacherCourseProgressRead,
    responses={
        401: {"description": "Missing or invalid access token."},
        403: {"description": "Teacher role required."},
        404: {"description": "Course is not owned by caller or is unavailable."},
        422: {"description": "Invalid course UUID or pagination parameters."},
    },
)
async def get_teacher_progress(
    course_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TeacherCourseProgressRead:
    try:
        return await service.get_teacher_course_progress(
            session, course_id=course_id, identity=identity, limit=limit, offset=offset
        )
    except service.ProgressForbidden as exc:
        raise HTTPException(status_code=403, detail="Teacher role required.") from exc
    except service.ProgressNotFound as exc:
        raise HTTPException(status_code=404, detail="Progress resource not found.") from exc

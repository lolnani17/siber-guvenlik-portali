"""Assignment endpoints (M3). Behaviour lives in app.assignments.service; errors are
application/problem+json with a `code` (see app.main)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.assignments import ai, service
from app.assignments.schemas import (
    AiGradeSuggestionRead,
    AssignmentCreate,
    AssignmentList,
    AssignmentRead,
    AssignmentUpdate,
    GradeWrite,
    Roster,
    RosterItem,
    StudentSubmissionRead,
    SubmissionWrite,
)
from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.core.config import Settings, get_settings
from app.db.session import get_db_session

router = APIRouter(tags=["assignments"])
# Submissions and grades are private educational records; no cache may keep them.
_PRIVATE = {"Cache-Control": "no-store"}


class AssignmentApiException(HTTPException):
    def __init__(self, *, status_code: int, detail: str, problem_code: str) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.problem_code = problem_code


def _http(exc: Exception) -> AssignmentApiException:
    if isinstance(exc, service.AssignmentNotFound):
        return AssignmentApiException(status_code=404, detail="Assignment resource not found.", problem_code="resource_not_found")
    if isinstance(exc, service.AssignmentForbidden):
        return AssignmentApiException(
            status_code=403, detail="The caller's role may not do this.", problem_code="insufficient_role"
        )
    if isinstance(exc, service.AssignmentConflict):
        return AssignmentApiException(status_code=409, detail=str(exc), problem_code=exc.code)
    if isinstance(exc, service.AssignmentInvalid):
        return AssignmentApiException(status_code=422, detail=str(exc), problem_code="validation_error")
    if isinstance(exc, ai.AiSuggestionError):
        error = AssignmentApiException(status_code=exc.status, detail=str(exc), problem_code=exc.code)
        if exc.retry_after:
            error.headers = {"Retry-After": str(exc.retry_after)}
        return error
    raise exc


_ERRORS = (
    service.AssignmentNotFound,
    service.AssignmentForbidden,
    service.AssignmentConflict,
    service.AssignmentInvalid,
    ai.AiSuggestionError,
)


@router.post("/courses/{course_id}/assignments", response_model=AssignmentRead, status_code=201)
async def create_assignment(
    course_id: UUID,
    payload: AssignmentCreate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AssignmentRead:
    try:
        return await service.create_assignment(session, course_id=course_id, identity=identity, payload=payload)
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.get("/courses/{course_id}/assignments", response_model=AssignmentList)
async def list_assignments(
    course_id: UUID,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AssignmentList:
    response.headers.update(_PRIVATE)
    try:
        return await service.list_assignments(session, course_id=course_id, identity=identity)
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.get("/courses/{course_id}/assignments/{assignment_id}", response_model=AssignmentRead)
async def get_assignment(
    course_id: UUID,
    assignment_id: UUID,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AssignmentRead:
    response.headers.update(_PRIVATE)
    try:
        return await service.get_assignment(
            session, course_id=course_id, assignment_id=assignment_id, identity=identity
        )
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.patch("/courses/{course_id}/assignments/{assignment_id}", response_model=AssignmentRead)
async def update_assignment(
    course_id: UUID,
    assignment_id: UUID,
    payload: AssignmentUpdate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AssignmentRead:
    try:
        return await service.update_assignment(
            session, course_id=course_id, assignment_id=assignment_id, identity=identity, payload=payload
        )
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.post("/courses/{course_id}/assignments/{assignment_id}/publish", response_model=AssignmentRead)
async def publish_assignment(
    course_id: UUID,
    assignment_id: UUID,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AssignmentRead:
    try:
        return await service.publish_assignment(
            session, course_id=course_id, assignment_id=assignment_id, identity=identity
        )
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.put("/assignments/{assignment_id}/submissions/me", response_model=StudentSubmissionRead)
async def put_my_submission(
    assignment_id: UUID,
    payload: SubmissionWrite,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> StudentSubmissionRead:
    """201 on the first submission; 200 when it replaces the text or replays the same request."""
    response.headers.update(_PRIVATE)
    try:
        submission, created = await service.put_my_submission(
            session, assignment_id=assignment_id, identity=identity, payload=payload
        )
    except _ERRORS as exc:
        raise _http(exc) from exc
    response.status_code = 201 if created else 200
    return submission


@router.get("/assignments/{assignment_id}/submissions/me", response_model=StudentSubmissionRead)
async def get_my_submission(
    assignment_id: UUID,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> StudentSubmissionRead:
    response.headers.update(_PRIVATE)
    try:
        return await service.get_my_submission(session, assignment_id=assignment_id, identity=identity)
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.get("/courses/{course_id}/assignments/{assignment_id}/submissions", response_model=Roster)
async def roster(
    course_id: UUID,
    assignment_id: UUID,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Roster:
    response.headers.update(_PRIVATE)
    try:
        result = await service.roster(session, course_id=course_id, assignment_id=assignment_id, identity=identity)
    except _ERRORS as exc:
        raise _http(exc) from exc
    result.ai_suggestions_enabled = settings.assignment_ai_suggestions
    return result


@router.put("/assignment-submissions/{submission_id}/grade", response_model=RosterItem)
async def grade_submission(
    submission_id: UUID,
    payload: GradeWrite,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> RosterItem:
    response.headers.update(_PRIVATE)
    try:
        return await service.grade_submission(
            session, submission_id=submission_id, identity=identity, payload=payload
        )
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.post("/assignment-submissions/{submission_id}/grade/approve", response_model=RosterItem)
async def approve_grade(
    submission_id: UUID,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> RosterItem:
    response.headers.update(_PRIVATE)
    try:
        return await service.approve_grade(session, submission_id=submission_id, identity=identity)
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.post(
    "/assignment-submissions/{submission_id}/ai-grade-suggestion",
    response_model=AiGradeSuggestionRead,
    status_code=201,
)
async def request_ai_suggestion(
    submission_id: UUID,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> AiGradeSuggestionRead:
    """Ask the model for a rubric suggestion. It is never a grade and never reaches the student."""
    response.headers.update(_PRIVATE)
    try:
        return await ai.request_suggestion(session, submission_id=submission_id, identity=identity, settings=settings)
    except _ERRORS as exc:
        raise _http(exc) from exc


@router.get("/assignment-submissions/{submission_id}/ai-grade-suggestion", response_model=AiGradeSuggestionRead)
async def latest_ai_suggestion(
    submission_id: UUID,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> AiGradeSuggestionRead:
    response.headers.update(_PRIVATE)
    try:
        return await ai.latest_suggestion(session, submission_id=submission_id, identity=identity)
    except _ERRORS as exc:
        raise _http(exc) from exc

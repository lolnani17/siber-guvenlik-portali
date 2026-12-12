from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.db.session import get_db_session
from app.quizzes import practice, service
from app.quizzes.schemas import (
    AnswersUpdate,
    AttemptStartRequest,
    AttemptSubmitRequest,
    QuizCreate,
    QuizList,
    QuizAttemptRead,
    QuizStudentRead,
    QuizTeacherRead,
    QuizUpdate,
    PracticeQuizGenerateRequest,
    PracticeQuizList,
    PracticeQuizRead,
    PracticeAttemptList,
    TeacherAttemptList,
)

router = APIRouter(tags=["quizzes"])


class QuizApiException(HTTPException):
    def __init__(self, *, status_code: int, detail: str, problem_code: str) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.problem_code = problem_code


def _raise_api_error(exc: Exception) -> None:
    if isinstance(exc, service.QuizNotFound):
        raise QuizApiException(
            status_code=404, detail="Quiz resource not found.", problem_code="resource_not_found"
        ) from exc
    if isinstance(exc, service.QuizForbidden):
        raise QuizApiException(
            status_code=403,
            detail="The caller is not allowed to access this quiz.",
            problem_code="insufficient_role",
        ) from exc
    if isinstance(exc, service.QuizIdempotencyConflict):
        raise QuizApiException(
            status_code=409,
            detail=str(exc),
            problem_code=exc.code,
        ) from exc
    if isinstance(exc, service.QuizConflict):
        raise QuizApiException(
            status_code=409, detail=str(exc), problem_code=exc.code
        ) from exc
    if isinstance(exc, service.QuizInvalid):
        raise QuizApiException(
            status_code=422, detail=str(exc), problem_code="validation_error"
        ) from exc
    raise exc


def _raise_practice_error(exc: Exception) -> None:
    if isinstance(exc, practice.PracticeQuizNotFound):
        raise QuizApiException(status_code=404, detail="Practice quiz resource not found.", problem_code="resource_not_found") from exc
    if isinstance(exc, practice.PracticeQuizForbidden):
        raise QuizApiException(status_code=403, detail="An enrolled student role is required.", problem_code="student_role_required") from exc
    if isinstance(exc, practice.PracticeQuizGenerationError):
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        error = QuizApiException(status_code=exc.status_code, detail=str(exc), problem_code=exc.code)
        error.headers = headers
        error.retryable = exc.retryable
        raise error from exc
    raise exc


@router.post(
    "/courses/{course_id}/practice-quizzes",
    response_model=PracticeQuizRead,
    status_code=201,
)
async def generate_practice_quiz(
    course_id: UUID,
    payload: PracticeQuizGenerateRequest,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PracticeQuizRead:
    try:
        quiz, replayed = await practice.generate_practice_quiz(
            session, course_id=course_id, identity=identity, payload=payload
        )
        if replayed:
            response.status_code = 200
        return quiz
    except (practice.PracticeQuizNotFound, practice.PracticeQuizForbidden, practice.PracticeQuizGenerationError) as exc:
        _raise_practice_error(exc)


@router.get(
    "/courses/{course_id}/practice-quizzes/{quiz_id}",
    response_model=PracticeQuizRead,
)
async def get_practice_quiz(
    course_id: UUID,
    quiz_id: UUID,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PracticeQuizRead:
    try:
        return await practice.get_practice_quiz(
            session, course_id=course_id, quiz_id=quiz_id, identity=identity
        )
    except (practice.PracticeQuizNotFound, practice.PracticeQuizForbidden) as exc:
        _raise_practice_error(exc)


@router.get(
    "/courses/{course_id}/practice-quizzes",
    response_model=PracticeQuizList,
)
async def list_practice_quizzes(
    course_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PracticeQuizList:
    try:
        items, total = await practice.list_practice_quizzes(
            session, course_id=course_id, identity=identity, limit=limit, offset=offset
        )
        return PracticeQuizList(items=items, total=total, limit=limit, offset=offset)
    except (practice.PracticeQuizNotFound, practice.PracticeQuizForbidden) as exc:
        _raise_practice_error(exc)


@router.get(
    "/courses/{course_id}/practice-quizzes/{quiz_id}/attempts",
    response_model=PracticeAttemptList,
)
async def list_practice_quiz_attempts(
    course_id: UUID,
    quiz_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> PracticeAttemptList:
    try:
        return await service.list_student_practice_attempts(
            session,
            course_id=course_id,
            quiz_id=quiz_id,
            identity=identity,
            limit=limit,
            offset=offset,
        )
    except (service.QuizNotFound, service.QuizForbidden) as exc:
        _raise_api_error(exc)


@router.post(
    "/courses/{course_id}/quizzes",
    response_model=QuizTeacherRead,
    status_code=201,
)
async def create_quiz(
    course_id: UUID,
    payload: QuizCreate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizTeacherRead:
    try:
        quiz = await service.create_quiz(
            session, course_id=course_id, identity=identity, payload=payload
        )
    except (service.QuizNotFound, service.QuizForbidden, service.QuizConflict, service.QuizInvalid) as exc:
        _raise_api_error(exc)
    return service.teacher_quiz_read(quiz)


@router.get("/courses/{course_id}/quizzes", response_model=QuizList)
async def list_quizzes(
    course_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizList:
    try:
        items, total = await service.list_quizzes(
            session, course_id=course_id, identity=identity, limit=limit, offset=offset
        )
    except (service.QuizNotFound, service.QuizForbidden) as exc:
        _raise_api_error(exc)
    return service.quiz_list_read(items, total, limit, offset)


@router.get(
    "/courses/{course_id}/quizzes/{quiz_id}",
    response_model=QuizTeacherRead | QuizStudentRead,
)
async def get_quiz(
    course_id: UUID,
    quiz_id: UUID,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizTeacherRead | QuizStudentRead:
    try:
        quiz = await service.get_quiz(session, quiz_id=quiz_id, identity=identity)
        if quiz.course_id != course_id:
            raise service.QuizNotFound
        if await service.can_manage_quiz(session, quiz=quiz, identity=identity):
            return service.teacher_quiz_read(quiz)
        return service.student_quiz_read(quiz)
    except (service.QuizNotFound, service.QuizForbidden) as exc:
        _raise_api_error(exc)


@router.patch(
    "/courses/{course_id}/quizzes/{quiz_id}",
    response_model=QuizTeacherRead,
)
async def update_quiz(
    course_id: UUID,
    quiz_id: UUID,
    payload: QuizUpdate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizTeacherRead:
    try:
        existing = await service.get_quiz(session, quiz_id=quiz_id, identity=identity)
        if existing.course_id != course_id:
            raise service.QuizNotFound
        quiz = await service.update_quiz(
            session, quiz_id=quiz_id, identity=identity, payload=payload
        )
    except (
        service.QuizNotFound,
        service.QuizForbidden,
        service.QuizConflict,
        service.QuizInvalid,
    ) as exc:
        _raise_api_error(exc)
    return service.teacher_quiz_read(quiz)


@router.post(
    "/courses/{course_id}/quizzes/{quiz_id}/publish",
    response_model=QuizTeacherRead,
)
async def publish_quiz(
    course_id: UUID,
    quiz_id: UUID,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizTeacherRead:
    try:
        existing = await service.get_quiz(session, quiz_id=quiz_id, identity=identity)
        if existing.course_id != course_id:
            raise service.QuizNotFound
        quiz = await service.publish_quiz(session, quiz_id=quiz_id, identity=identity)
    except (
        service.QuizNotFound,
        service.QuizForbidden,
        service.QuizConflict,
        service.QuizInvalid,
    ) as exc:
        _raise_api_error(exc)
    return service.teacher_quiz_read(quiz)


@router.post(
    "/courses/{course_id}/quizzes/{quiz_id}/archive",
    response_model=QuizTeacherRead,
)
async def archive_quiz(
    course_id: UUID,
    quiz_id: UUID,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizTeacherRead:
    try:
        existing = await service.get_quiz(session, quiz_id=quiz_id, identity=identity)
        if existing.course_id != course_id:
            raise service.QuizNotFound
        quiz = await service.archive_quiz(session, quiz_id=quiz_id, identity=identity)
    except (service.QuizNotFound, service.QuizForbidden, service.QuizConflict) as exc:
        _raise_api_error(exc)
    return service.teacher_quiz_read(quiz)


@router.post(
    "/quizzes/{quiz_id}/attempts",
    status_code=201,
    response_model=QuizAttemptRead,
    response_model_exclude_none=True,
)
async def start_attempt(
    quiz_id: UUID,
    payload: AttemptStartRequest,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizAttemptRead:
    try:
        attempt, replayed = await service.start_attempt(
            session,
            quiz_id=quiz_id,
            identity=identity,
            client_request_id=payload.client_request_id,
        )
        if replayed:
            response.status_code = 200
        attempt = await service.get_attempt(session, attempt_id=attempt.id, identity=identity)
        return service.attempt_read(attempt)
    except (
        service.QuizNotFound,
        service.QuizForbidden,
        service.QuizConflict,
        service.QuizIdempotencyConflict,
    ) as exc:
        _raise_api_error(exc)


@router.put(
    "/quiz-attempts/{attempt_id}/answers",
    response_model=QuizAttemptRead,
    response_model_exclude_none=True,
)
async def save_answers(
    attempt_id: UUID,
    payload: AnswersUpdate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizAttemptRead:
    try:
        attempt = await service.save_answers(
            session, attempt_id=attempt_id, identity=identity, answers=payload.answers
        )
        return service.attempt_read(attempt)
    except (
        service.QuizNotFound,
        service.QuizForbidden,
        service.QuizConflict,
        service.QuizInvalid,
    ) as exc:
        _raise_api_error(exc)


@router.post(
    "/quiz-attempts/{attempt_id}/submit",
    response_model=QuizAttemptRead,
    response_model_exclude_none=True,
)
async def submit_attempt(
    attempt_id: UUID,
    payload: AttemptSubmitRequest,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizAttemptRead:
    try:
        attempt, _quiz, replayed = await service.submit_attempt(
            session,
            attempt_id=attempt_id,
            identity=identity,
            client_request_id=payload.client_request_id,
        )
        response.status_code = 200 if replayed else 201
        return service.attempt_read(attempt)
    except (
        service.QuizNotFound,
        service.QuizForbidden,
        service.QuizConflict,
        service.QuizInvalid,
        service.QuizIdempotencyConflict,
    ) as exc:
        _raise_api_error(exc)


@router.get(
    "/quiz-attempts/{attempt_id}",
    response_model=QuizAttemptRead,
    response_model_exclude_none=True,
)
async def get_attempt(
    attempt_id: UUID,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> QuizAttemptRead:
    try:
        attempt = await service.get_attempt(session, attempt_id=attempt_id, identity=identity)
        can_see_key = await service.can_manage_quiz(
            session, quiz=attempt.quiz, identity=identity
        )
        return service.attempt_read(attempt, can_see_key=can_see_key)
    except (service.QuizNotFound, service.QuizForbidden) as exc:
        _raise_api_error(exc)


@router.get(
    "/courses/{course_id}/quizzes/{quiz_id}/attempts",
    response_model=TeacherAttemptList,
)
async def list_attempts(
    course_id: UUID,
    quiz_id: UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=1_000_000),
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TeacherAttemptList:
    try:
        quiz = await service.get_quiz(session, quiz_id=quiz_id, identity=identity)
        if quiz.course_id != course_id:
            raise service.QuizNotFound
        items, total = await service.list_teacher_attempts(
            session,
            quiz_id=quiz_id,
            identity=identity,
            limit=limit,
            offset=offset,
        )
    except (service.QuizNotFound, service.QuizForbidden) as exc:
        _raise_api_error(exc)
    return service.teacher_attempt_list_read(items, total, limit, offset)

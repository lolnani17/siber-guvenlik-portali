from dataclasses import dataclass, field
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.schemas import CurrentUser
from app.courses import service as course_service
from app.courses.models import Course, Enrollment
from app.quizzes.models import Quiz, QuizAttempt, QuizAttemptAnswer, QuizOption, QuizQuestion
from app.quizzes.schemas import (
    AnswerVisibility,
    AttemptAnswerRead,
    QuestionStudentRead,
    QuestionTeacherRead,
    QuizAttemptRead,
    QuizCreate,
    QuizList,
    QuizListItem,
    QuizMode,
    PracticeAttemptList,
    PracticeAttemptListItem,
    QuestionCreate,
    QuizStatus,
    QuizStudentRead,
    QuizTeacherRead,
    QuizUpdate,
    TeacherAttemptList,
    TeacherAttemptRead,
)
from app.users.service import get_or_create_user


@dataclass(frozen=True)
class ProgressQuestionActivity:
    topic: str | None
    difficulty: str | None
    is_correct: bool


@dataclass
class ProgressAttemptActivity:
    attempt_id: UUID
    quiz_id: UUID
    quiz_title: str
    mode: str
    started_at: datetime
    submitted_at: datetime
    score_points: int | None
    max_points: int | None
    score_percent: Decimal | None
    questions: list[ProgressQuestionActivity] = field(default_factory=list)


async def get_student_progress_activities(
    session: AsyncSession, *, course_id: UUID, user_id: UUID
) -> list[ProgressAttemptActivity]:
    """Return this student's submitted quiz activity without answer-key material."""
    activities = await get_course_progress_activities(
        session, course_id=course_id, user_ids=[user_id]
    )
    return activities.get(user_id, [])


async def get_course_progress_activities(
    session: AsyncSession, *, course_id: UUID, user_ids: Sequence[UUID]
) -> dict[UUID, list[ProgressAttemptActivity]]:
    """Read submitted activity for the specified enrolled-course roster only."""
    if not user_ids:
        return {}
    is_correct = QuizAttemptAnswer.selected_option_key == QuizQuestion.correct_option_key
    statement = (
        select(
            QuizAttempt.user_id,
            QuizAttempt,
            Quiz,
            QuizQuestion.topic,
            QuizQuestion.difficulty,
            is_correct.label("is_correct"),
        )
        .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
        .outerjoin(QuizAttemptAnswer, QuizAttemptAnswer.attempt_id == QuizAttempt.id)
        .outerjoin(QuizQuestion, QuizQuestion.id == QuizAttemptAnswer.question_id)
        .where(
            Quiz.course_id == course_id,
            QuizAttempt.user_id.in_(user_ids),
            QuizAttempt.status == "submitted",
            QuizAttempt.submitted_at.is_not(None),
            QuizAttempt.mode == Quiz.mode,
            Quiz.mode.in_(("teacher", "practice")),
        )
        .order_by(QuizAttempt.submitted_at, QuizAttempt.id, QuizQuestion.position)
    )
    result = await session.execute(statement)
    activities: dict[UUID, dict[UUID, ProgressAttemptActivity]] = {
        user_id: {} for user_id in user_ids
    }
    for user_id, attempt, quiz, topic, difficulty, answer_correct in result:
        student_activities = activities[user_id]
        activity = student_activities.get(attempt.id)
        if activity is None:
            activity = ProgressAttemptActivity(
                attempt_id=attempt.id,
                quiz_id=quiz.id,
                quiz_title=quiz.title,
                mode=quiz.mode,
                started_at=attempt.started_at,
                submitted_at=attempt.submitted_at,
                score_points=attempt.score_points,
                max_points=attempt.max_points,
                score_percent=attempt.score_percent,
            )
            student_activities[attempt.id] = activity
        if answer_correct is not None:
            activity.questions.append(
                ProgressQuestionActivity(
                    topic=topic or quiz.topic,
                    difficulty=difficulty or quiz.difficulty,
                    is_correct=bool(answer_correct),
                )
            )
    return {user_id: list(items.values()) for user_id, items in activities.items()}


class QuizNotFound(Exception):
    pass


class QuizForbidden(Exception):
    pass


class QuizConflict(Exception):
    def __init__(self, detail: str, *, code: str = "quiz_conflict") -> None:
        super().__init__(detail)
        self.code = code


class QuizIdempotencyConflict(QuizConflict):
    def __init__(self, detail: str) -> None:
        super().__init__(detail, code="idempotency_key_reused")


class QuizInvalid(Exception):
    pass


async def _identity_user_id(session: AsyncSession, identity: CurrentUser) -> UUID:
    return (await get_or_create_user(session, identity)).id


def _is_owner(course: Course, identity: CurrentUser, user_id: UUID) -> bool:
    return "admin" in identity.roles or (
        "teacher" in identity.roles and course.owner_user_id == user_id
    )


async def _course_for_user(
    session: AsyncSession, course_id: UUID, identity: CurrentUser, user_id: UUID
) -> Course:
    try:
        return await course_service.get_course(
            session, course_id=course_id, identity=identity, user_id=user_id
        )
    except course_service.CourseNotFoundError as exc:
        raise QuizNotFound from exc
    except course_service.CourseForbiddenError as exc:
        raise QuizForbidden from exc


def _add_questions(quiz: Quiz, questions: list) -> None:
    for position, question_data in enumerate(questions, start=1):
        question = QuizQuestion(
            position=position,
            prompt=question_data.prompt,
            correct_option_key=question_data.correct_option_id,
            explanation=question_data.explanation,
            origin="teacher",
        )
        question.options = [
            QuizOption(option_key=option.id, position=index, text=option.text)
            for index, option in enumerate(question_data.options, start=1)
        ]
        quiz.questions.append(question)


async def create_quiz(
    session: AsyncSession, *, course_id: UUID, identity: CurrentUser, payload: QuizCreate
) -> Quiz:
    if not identity.roles.intersection({"teacher", "admin"}):
        raise QuizForbidden
    user_id = await _identity_user_id(session, identity)
    course = await _course_for_user(session, course_id, identity, user_id)
    if not _is_owner(course, identity, user_id):
        raise QuizForbidden

    quiz = Quiz(
        course_id=course.id,
        created_by_user_id=user_id,
        mode=QuizMode.TEACHER.value,
        status=QuizStatus.DRAFT.value,
        title=payload.title,
        description=payload.description,
        attempt_limit=payload.attempt_limit,
        answer_visibility=payload.answer_visibility.value,
        opens_at=payload.opens_at,
        closes_at=payload.closes_at,
    )
    _add_questions(quiz, payload.questions)
    session.add(quiz)
    await session.commit()
    return await get_quiz(session, quiz_id=quiz.id, identity=identity)


async def list_quizzes(
    session: AsyncSession,
    *,
    course_id: UUID,
    identity: CurrentUser,
    limit: int,
    offset: int,
) -> tuple[list[Quiz], int]:
    user_id = await _identity_user_id(session, identity)
    course = await _course_for_user(session, course_id, identity, user_id)
    owner = _is_owner(course, identity, user_id)
    if not owner and "student" not in identity.roles:
        raise QuizForbidden
    filters = [Quiz.course_id == course_id, Quiz.mode == QuizMode.TEACHER.value]
    if not owner:
        filters.append(Quiz.status == QuizStatus.PUBLISHED.value)
    total = await session.scalar(select(func.count()).select_from(Quiz).where(*filters))
    result = await session.execute(
        select(Quiz)
        .where(*filters)
        .order_by(Quiz.created_at.desc(), Quiz.id)
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all()), int(total or 0)


async def get_quiz(
    session: AsyncSession,
    *,
    quiz_id: UUID,
    identity: CurrentUser,
    lock: bool = False,
    user_id: UUID | None = None,
    allow_archived: bool = False,
) -> Quiz:
    if user_id is None:
        user_id = await _identity_user_id(session, identity)
    statement = (
        select(Quiz)
        .where(Quiz.id == quiz_id)
        .options(
            selectinload(Quiz.questions).selectinload(QuizQuestion.options),
            selectinload(Quiz.questions).selectinload(QuizQuestion.sources),
        )
    )
    if lock:
        statement = statement.with_for_update()
    quiz = (await session.execute(statement)).scalar_one_or_none()
    if quiz is None:
        raise QuizNotFound
    course = await _course_for_user(session, quiz.course_id, identity, user_id)
    if quiz.mode == QuizMode.PRACTICE.value:
        # Practice material and attempts are private to the enrolled student who requested it.
        # A teacher who owns the course must not gain access to practice answer keys/results.
        if "student" not in identity.roles or quiz.created_by_user_id != user_id:
            raise QuizNotFound
        if quiz.status != QuizStatus.PUBLISHED.value and not allow_archived:
            raise QuizNotFound
        return quiz
    if _is_owner(course, identity, user_id):
        return quiz
    student_visible = quiz.status == QuizStatus.PUBLISHED.value or (
        allow_archived and quiz.status == QuizStatus.ARCHIVED.value
    )
    if "student" not in identity.roles or not student_visible:
        raise QuizNotFound
    return quiz


async def update_quiz(
    session: AsyncSession, *, quiz_id: UUID, identity: CurrentUser, payload: QuizUpdate
) -> Quiz:
    user_id = await _identity_user_id(session, identity)
    quiz = await get_quiz(
        session, quiz_id=quiz_id, identity=identity, lock=True, user_id=user_id
    )
    course = await _course_for_user(session, quiz.course_id, identity, user_id)
    if not _is_owner(course, identity, user_id):
        raise QuizForbidden
    if quiz.status != QuizStatus.DRAFT.value:
        raise QuizConflict("Only draft quizzes can be edited.", code="quiz_immutable")

    values = payload.model_dump(exclude_unset=True)
    proposed_opens_at = values.get("opens_at", quiz.opens_at)
    proposed_closes_at = values.get("closes_at", quiz.closes_at)
    if (
        proposed_opens_at is not None
        and proposed_closes_at is not None
        and proposed_closes_at <= proposed_opens_at
    ):
        raise QuizInvalid("closes_at must be later than opens_at.")
    if "questions" in values:
        quiz.questions.clear()
        await session.flush()
        questions = values.pop("questions")
        _add_questions(quiz, [QuestionCreate.model_validate(question) for question in questions])
    if "answer_visibility" in values and values["answer_visibility"] is not None:
        values["answer_visibility"] = values["answer_visibility"].value
    for field, value in values.items():
        if field == "attempt_limit" and value is None:
            raise QuizInvalid("attempt_limit cannot be null.")
        setattr(quiz, field, value)
    if quiz.answer_visibility == AnswerVisibility.AFTER_CLOSE.value and quiz.closes_at is None:
        raise QuizInvalid("closes_at is required when answer_visibility is after_close.")
    await session.commit()
    return await get_quiz(session, quiz_id=quiz_id, identity=identity)


async def publish_quiz(
    session: AsyncSession, *, quiz_id: UUID, identity: CurrentUser
) -> Quiz:
    user_id = await _identity_user_id(session, identity)
    quiz = await get_quiz(
        session, quiz_id=quiz_id, identity=identity, lock=True, user_id=user_id
    )
    course = await _course_for_user(session, quiz.course_id, identity, user_id)
    if not _is_owner(course, identity, user_id):
        raise QuizForbidden
    if quiz.status != QuizStatus.DRAFT.value:
        raise QuizConflict("Only draft quizzes can be published.")
    if not quiz.questions:
        raise QuizInvalid("A quiz must contain questions before publication.")
    if any(question.approval_status == "pending" for question in quiz.questions):
        raise QuizConflict(
            "AI-generated questions require teacher approval before publication.",
            code="quiz_approval_required",
        )
    quiz.status = QuizStatus.PUBLISHED.value
    await session.commit()
    return await get_quiz(session, quiz_id=quiz_id, identity=identity)


async def archive_quiz(
    session: AsyncSession, *, quiz_id: UUID, identity: CurrentUser
) -> Quiz:
    user_id = await _identity_user_id(session, identity)
    quiz = await get_quiz(
        session, quiz_id=quiz_id, identity=identity, lock=True, user_id=user_id
    )
    course = await _course_for_user(session, quiz.course_id, identity, user_id)
    if not _is_owner(course, identity, user_id):
        raise QuizForbidden
    if quiz.status != QuizStatus.PUBLISHED.value:
        raise QuizConflict("Only published quizzes can be archived.")
    quiz.status = QuizStatus.ARCHIVED.value
    await session.commit()
    return await get_quiz(session, quiz_id=quiz_id, identity=identity)


async def start_attempt(
    session: AsyncSession,
    *,
    quiz_id: UUID,
    identity: CurrentUser,
    client_request_id: UUID,
) -> tuple[QuizAttempt, bool]:
    if "student" not in identity.roles:
        raise QuizForbidden
    user_id = await _identity_user_id(session, identity)
    quiz = await get_quiz(
        session,
        quiz_id=quiz_id,
        identity=identity,
        lock=True,
        user_id=user_id,
        allow_archived=True,
    )

    existing = await session.scalar(
        select(QuizAttempt).where(
            QuizAttempt.user_id == user_id,
            QuizAttempt.client_request_id == client_request_id,
        )
    )
    if existing is not None:
        if existing.quiz_id != quiz_id:
            raise QuizIdempotencyConflict("client_request_id was already used for another quiz.")
        return existing, True

    if quiz.status != QuizStatus.PUBLISHED.value:
        raise QuizNotFound

    now = datetime.now(UTC)
    if quiz.opens_at and now < quiz.opens_at:
        raise QuizConflict("This quiz is not open yet.")
    if quiz.closes_at and now > quiz.closes_at:
        raise QuizConflict("This quiz is closed.")

    if quiz.attempt_limit is not None:
        used = await session.scalar(
            select(func.count()).select_from(QuizAttempt).where(
                QuizAttempt.quiz_id == quiz_id, QuizAttempt.user_id == user_id
            )
        )
        if int(used or 0) >= quiz.attempt_limit:
            raise QuizConflict(
                "The quiz attempt limit has been reached.", code="quiz_attempt_limit_reached"
            )

    attempt = QuizAttempt(
        quiz_id=quiz_id,
        user_id=user_id,
        mode=quiz.mode,
        client_request_id=client_request_id,
        status="in_progress",
    )
    session.add(attempt)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        existing = await session.scalar(
            select(QuizAttempt).where(
                QuizAttempt.user_id == user_id,
                QuizAttempt.client_request_id == client_request_id,
            )
        )
        if existing is None:
            raise
        if existing.quiz_id != quiz_id:
            raise QuizIdempotencyConflict(
                "client_request_id was already used for another quiz."
            ) from exc
        return existing, True
    await session.refresh(attempt)
    return attempt, False


async def save_answers(
    session: AsyncSession,
    *,
    attempt_id: UUID,
    identity: CurrentUser,
    answers: list,
) -> QuizAttempt:
    if "student" not in identity.roles:
        raise QuizForbidden
    user_id = await _identity_user_id(session, identity)
    attempt = await session.scalar(
        select(QuizAttempt)
        .where(QuizAttempt.id == attempt_id)
        .options(selectinload(QuizAttempt.answers))
        .with_for_update()
    )
    if attempt is None or attempt.user_id != user_id:
        raise QuizNotFound
    if attempt.status != "in_progress":
        raise QuizConflict("Submitted attempts cannot be changed.", code="quiz_attempt_submitted")
    quiz = await get_quiz(
        session, quiz_id=attempt.quiz_id, identity=identity, user_id=user_id
    )
    question_ids = {question.id for question in quiz.questions}
    supplied_ids = {answer.question_id for answer in answers}
    if not supplied_ids.issubset(question_ids):
        raise QuizInvalid("An answer references a question outside this quiz.")

    question_by_id = {question.id: question for question in quiz.questions}
    for answer in answers:
        allowed = {option.option_key for option in question_by_id[answer.question_id].options}
        if answer.selected_option_id not in allowed:
            raise QuizInvalid("An answer references an option outside its question.")

    for old_answer in list(attempt.answers):
        await session.delete(old_answer)
    await session.flush()
    attempt.answers = [
        QuizAttemptAnswer(
            question_id=answer.question_id,
            selected_option_key=answer.selected_option_id,
        )
        for answer in answers
    ]
    await session.commit()
    return await get_attempt(session, attempt_id=attempt_id, identity=identity)


async def submit_attempt(
    session: AsyncSession,
    *,
    attempt_id: UUID,
    identity: CurrentUser,
    client_request_id: UUID,
) -> tuple[QuizAttempt, Quiz, bool]:
    if "student" not in identity.roles:
        raise QuizForbidden
    user_id = await _identity_user_id(session, identity)
    attempt = await session.scalar(
        select(QuizAttempt)
        .where(QuizAttempt.id == attempt_id)
        .options(selectinload(QuizAttempt.answers))
        .with_for_update()
    )
    if attempt is None or attempt.user_id != user_id:
        raise QuizNotFound
    quiz = await get_quiz(
        session, quiz_id=attempt.quiz_id, identity=identity, user_id=user_id
    )
    if attempt.status == "submitted":
        if attempt.submission_request_id != client_request_id:
            raise QuizIdempotencyConflict(
                "The attempt was already submitted with another request ID."
            )
        return attempt, quiz, True

    correct_by_question = {question.id: question.correct_option_key for question in quiz.questions}
    answer_by_question = {answer.question_id: answer.selected_option_key for answer in attempt.answers}
    correct = sum(
        1 for question_id, selected in answer_by_question.items()
        if correct_by_question.get(question_id) == selected
    )
    max_points = len(quiz.questions)
    if max_points == 0:
        raise QuizInvalid("A quiz with no questions cannot be submitted.")
    attempt.status = "submitted"
    attempt.submission_request_id = client_request_id
    attempt.score_points = correct
    attempt.max_points = max_points
    attempt.score_percent = (Decimal(correct * 100) / Decimal(max_points)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    attempt.submitted_at = datetime.now(UTC)
    await session.commit()
    refreshed = await get_attempt(session, attempt_id=attempt_id, identity=identity)
    return refreshed, quiz, False


def _student_question(question: QuizQuestion) -> QuestionStudentRead:
    return QuestionStudentRead(
        id=question.id,
        position=question.position,
        prompt=question.prompt,
        options=[{"id": option.option_key, "text": option.text} for option in question.options],
        sources=[
            {
                "document_id": source.document_id,
                "chunk_id": source.chunk_id,
                "title": source.title,
                "section": source.section,
                "page": source.page,
            }
            for source in question.sources
        ],
    )


def _teacher_question(question: QuizQuestion) -> QuestionTeacherRead:
    return QuestionTeacherRead(
        id=question.id,
        position=question.position,
        prompt=question.prompt,
        options=[{"id": option.option_key, "text": option.text} for option in question.options],
        correct_option_id=question.correct_option_key,
        explanation=question.explanation,
    )


def student_quiz_read(quiz: Quiz) -> QuizStudentRead:
    return QuizStudentRead(
        id=quiz.id,
        course_id=quiz.course_id,
        title=quiz.title,
        description=quiz.description,
        mode=QuizMode(quiz.mode),
        status=QuizStatus(quiz.status),
        attempt_limit=quiz.attempt_limit,
        answer_visibility=AnswerVisibility(quiz.answer_visibility),
        opens_at=quiz.opens_at,
        closes_at=quiz.closes_at,
        questions=[_student_question(question) for question in quiz.questions],
        created_at=quiz.created_at,
        updated_at=quiz.updated_at,
    )


def teacher_quiz_read(quiz: Quiz) -> QuizTeacherRead:
    return QuizTeacherRead(
        id=quiz.id,
        course_id=quiz.course_id,
        title=quiz.title,
        description=quiz.description,
        mode=QuizMode(quiz.mode),
        status=QuizStatus(quiz.status),
        attempt_limit=quiz.attempt_limit,
        answer_visibility=AnswerVisibility(quiz.answer_visibility),
        opens_at=quiz.opens_at,
        closes_at=quiz.closes_at,
        questions=[_teacher_question(question) for question in quiz.questions],
        created_by_user_id=quiz.created_by_user_id,
        created_at=quiz.created_at,
        updated_at=quiz.updated_at,
    )


async def get_attempt(
    session: AsyncSession, *, attempt_id: UUID, identity: CurrentUser
) -> QuizAttempt:
    user_id = await _identity_user_id(session, identity)
    attempt = await session.scalar(
        select(QuizAttempt)
        .where(QuizAttempt.id == attempt_id)
        .options(
            selectinload(QuizAttempt.answers),
            selectinload(QuizAttempt.quiz)
            .selectinload(Quiz.questions)
            .selectinload(QuizQuestion.options),
            selectinload(QuizAttempt.quiz)
            .selectinload(Quiz.questions)
            .selectinload(QuizQuestion.sources),
        )
    )
    if attempt is None:
        raise QuizNotFound
    course = await _course_for_user(session, attempt.quiz.course_id, identity, user_id)
    if attempt.quiz.mode == QuizMode.PRACTICE.value:
        if "student" not in identity.roles or attempt.user_id != user_id:
            raise QuizNotFound
    elif attempt.user_id != user_id and not _is_owner(course, identity, user_id):
        raise QuizNotFound
    return attempt


def attempt_read(attempt: QuizAttempt, *, can_see_key: bool = False) -> QuizAttemptRead:
    quiz = attempt.quiz
    question_reads = [_student_question(question) for question in quiz.questions]
    answer_map = {answer.question_id: answer.selected_option_key for answer in attempt.answers}
    visibility_open = (
        quiz.answer_visibility == AnswerVisibility.AFTER_SUBMISSION.value
        and attempt.status == "submitted"
    ) or (
        quiz.answer_visibility == AnswerVisibility.AFTER_CLOSE.value
        and attempt.status == "submitted"
        and quiz.closes_at is not None
        and datetime.now(UTC) >= quiz.closes_at
    )
    reveal = can_see_key or visibility_open
    answers = []
    for question in quiz.questions:
        selected = answer_map.get(question.id)
        correct = question.correct_option_key
        answers.append(
            AttemptAnswerRead(
                question_id=question.id,
                selected_option_id=selected,
                correct_option_id=correct if reveal else None,
                is_correct=(selected == correct) if reveal and selected is not None else None,
                explanation=question.explanation if reveal else None,
            )
        )
    return QuizAttemptRead(
        id=attempt.id,
        quiz_id=attempt.quiz_id,
        mode=QuizMode(attempt.mode),
        status=attempt.status,
        started_at=attempt.started_at,
        submitted_at=attempt.submitted_at,
        score_points=attempt.score_points,
        max_points=attempt.max_points,
        score_percent=attempt.score_percent,
        questions=question_reads,
        answers=answers,
    )


async def list_teacher_attempts(
    session: AsyncSession,
    *,
    quiz_id: UUID,
    identity: CurrentUser,
    limit: int,
    offset: int,
) -> tuple[list[QuizAttempt], int]:
    quiz = await get_quiz(session, quiz_id=quiz_id, identity=identity)
    user_id = await _identity_user_id(session, identity)
    course = await _course_for_user(session, quiz.course_id, identity, user_id)
    if not _is_owner(course, identity, user_id):
        raise QuizForbidden
    if quiz.mode != QuizMode.TEACHER.value:
        raise QuizNotFound
    filters = [QuizAttempt.quiz_id == quiz_id, QuizAttempt.mode == QuizMode.TEACHER.value]
    total = await session.scalar(select(func.count()).select_from(QuizAttempt).where(*filters))
    result = await session.execute(
        select(QuizAttempt)
        .where(*filters)
        .order_by(QuizAttempt.started_at.desc(), QuizAttempt.id)
        .limit(limit)
        .offset(offset)
    )
    return list(result.scalars().all()), int(total or 0)


async def list_student_practice_attempts(
    session: AsyncSession,
    *,
    course_id: UUID,
    quiz_id: UUID,
    identity: CurrentUser,
    limit: int,
    offset: int,
) -> PracticeAttemptList:
    if "student" not in identity.roles:
        raise QuizForbidden
    user_id = await _identity_user_id(session, identity)
    quiz = await get_quiz(session, quiz_id=quiz_id, identity=identity, user_id=user_id)
    if quiz.course_id != course_id or quiz.mode != QuizMode.PRACTICE.value:
        raise QuizNotFound

    filters = (
        QuizAttempt.quiz_id == quiz_id,
        QuizAttempt.user_id == user_id,
        QuizAttempt.mode == QuizMode.PRACTICE.value,
    )
    total = await session.scalar(select(func.count()).select_from(QuizAttempt).where(*filters))
    result = await session.execute(
        select(QuizAttempt)
        .where(*filters)
        .order_by(
            QuizAttempt.submitted_at.desc().nulls_last(),
            QuizAttempt.started_at.desc(),
            QuizAttempt.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    return PracticeAttemptList(
        items=[
            PracticeAttemptListItem(
                id=attempt.id,
                quiz_id=attempt.quiz_id,
                status=attempt.status,
                started_at=attempt.started_at,
                submitted_at=attempt.submitted_at,
                score_points=attempt.score_points,
                max_points=attempt.max_points,
                score_percent=attempt.score_percent,
            )
            for attempt in result.scalars().all()
        ],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


async def can_manage_quiz(
    session: AsyncSession, *, quiz: Quiz, identity: CurrentUser
) -> bool:
    user_id = await _identity_user_id(session, identity)
    course = await _course_for_user(session, quiz.course_id, identity, user_id)
    return _is_owner(course, identity, user_id)


def quiz_list_read(items: list[Quiz], total: int, limit: int, offset: int) -> QuizList:
    return QuizList(
        items=[
            QuizListItem(
                id=quiz.id,
                course_id=quiz.course_id,
                title=quiz.title,
                mode=QuizMode(quiz.mode),
                status=QuizStatus(quiz.status),
                attempt_limit=quiz.attempt_limit,
                opens_at=quiz.opens_at,
                closes_at=quiz.closes_at,
                created_at=quiz.created_at,
            )
            for quiz in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def teacher_attempt_list_read(
    items: list[QuizAttempt], total: int, limit: int, offset: int
) -> TeacherAttemptList:
    return TeacherAttemptList(
        items=[
            TeacherAttemptRead(
                id=attempt.id,
                quiz_id=attempt.quiz_id,
                student_user_id=attempt.user_id,
                status=attempt.status,
                started_at=attempt.started_at,
                submitted_at=attempt.submitted_at,
                score_points=attempt.score_points,
                max_points=attempt.max_points,
                score_percent=attempt.score_percent,
            )
            for attempt in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )

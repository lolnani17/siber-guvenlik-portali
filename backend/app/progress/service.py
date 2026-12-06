from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import CurrentUser
from app.courses import service as course_service
from app.progress.schemas import (
    DifficultyBreakdown,
    QuizStatistics,
    RepeatedAttemptInfo,
    ScoreHistoryPage,
    ScoreHistoryItem,
    StudentProgressRead,
    TopicPerformance,
)
from app.quizzes import service as quiz_service
from app.users.models import User


class ProgressNotFound(Exception):
    """Course or student progress is not visible to the caller."""


class ProgressForbidden(Exception):
    """Caller does not have the student role required by this endpoint."""


def _percent(numerator: int, denominator: int) -> Decimal:
    return (Decimal(numerator * 100) / Decimal(denominator)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def _statistics(
    activities: Sequence[quiz_service.ProgressAttemptActivity], mode: str
) -> QuizStatistics:
    selected = [item for item in activities if item.mode == mode]
    answered = [question for item in selected for question in item.questions]
    scored = [
        item for item in selected
        if item.score_points is not None and item.max_points is not None and item.max_points > 0
    ]
    max_points = sum(item.max_points for item in scored)
    score_points = sum(item.score_points for item in scored)
    return QuizStatistics(
        completed_attempts=len(selected),
        distinct_completed_quizzes=len({item.quiz_id for item in selected}),
        scored_attempts=len(scored),
        total_questions_answered=len(answered),
        correct_answers=sum(question.is_correct for question in answered),
        incorrect_answers=sum(not question.is_correct for question in answered),
        average_score_percent=_percent(score_points, max_points) if max_points else None,
    )


async def get_my_course_progress(
    session: AsyncSession,
    *,
    course_id: UUID,
    identity: CurrentUser,
    limit: int = 30,
    offset: int = 0,
) -> StudentProgressRead:
    if "student" not in identity.roles:
        raise ProgressForbidden

    user = await session.scalar(select(User).where(User.keycloak_sub == identity.sub))
    if user is None:
        raise ProgressNotFound

    try:
        await course_service.get_course(
            session, course_id=course_id, identity=identity, user_id=user.id
        )
    except (course_service.CourseNotFoundError, course_service.CourseForbiddenError) as exc:
        raise ProgressNotFound from exc

    activities = await quiz_service.get_student_progress_activities(
        session, course_id=course_id, user_id=user.id
    )
    answered = [question for item in activities for question in item.questions]
    correct_answers = sum(question.is_correct for question in answered)

    topic_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    difficulty_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for activity in activities:
        for question in activity.questions:
            if question.topic:
                topic_counts[question.topic][0] += 1
                topic_counts[question.topic][1] += int(question.is_correct)
            if question.difficulty in {"easy", "medium", "hard"}:
                difficulty_counts[question.difficulty][0] += 1
                difficulty_counts[question.difficulty][1] += int(question.is_correct)

    history = [
        ScoreHistoryItem(
            attempt_id=item.attempt_id,
            quiz_id=item.quiz_id,
            quiz_title=item.quiz_title,
            mode=item.mode,
            started_at=item.started_at,
            submitted_at=item.submitted_at,
            score_points=item.score_points,
            max_points=item.max_points,
            score_percent=item.score_percent,
        )
        for item in activities
    ]
    latest_first_page = list(reversed(history))[offset : offset + limit]
    chronological_page = list(reversed(latest_first_page))

    by_quiz: dict[UUID, list[quiz_service.ProgressAttemptActivity]] = defaultdict(list)
    for activity in activities:
        by_quiz[activity.quiz_id].append(activity)
    repeated: list[RepeatedAttemptInfo] = []
    for quiz_activities in by_quiz.values():
        if len(quiz_activities) < 2:
            continue
        latest = quiz_activities[-1]
        repeated.append(
            RepeatedAttemptInfo(
                quiz_id=latest.quiz_id,
                quiz_title=latest.quiz_title,
                mode=latest.mode,
                completed_attempts=len(quiz_activities),
                latest_submitted_at=latest.submitted_at,
                latest_score_percent=latest.score_percent,
            )
        )
    repeated.sort(key=lambda item: item.latest_submitted_at, reverse=True)

    official = _statistics(activities, "teacher")
    practice = _statistics(activities, "practice")
    return StudentProgressRead(
        course_id=course_id,
        completed_attempts=len(activities),
        distinct_completed_quizzes=len(by_quiz),
        total_questions_answered=len(answered),
        correct_answers=correct_answers,
        incorrect_answers=len(answered) - correct_answers,
        topic_performance=[
            TopicPerformance(
                topic=topic,
                questions_answered=counts[0],
                correct_answers=counts[1],
                incorrect_answers=counts[0] - counts[1],
                success_percent=_percent(counts[1], counts[0]),
            )
            for topic, counts in sorted(topic_counts.items())
        ],
        chronological_score_history=ScoreHistoryPage(
            items=chronological_page,
            total=len(history),
            limit=limit,
            offset=offset,
        ),
        difficulty_breakdown=[
            DifficultyBreakdown(
                difficulty=difficulty,
                questions_answered=counts[0],
                correct_answers=counts[1],
                incorrect_answers=counts[0] - counts[1],
                success_percent=_percent(counts[1], counts[0]),
            )
            for difficulty, counts in sorted(difficulty_counts.items())
        ],
        practice_quiz_statistics=practice,
        official_quiz_statistics=official,
        repeated_attempt_information=repeated,
        recent_activity=list(reversed(history[-10:])),
    )

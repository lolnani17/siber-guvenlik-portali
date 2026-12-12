from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import CurrentUser
from app.courses import service as course_service
from app.progress.schemas import (
    ClassModePerformance,
    ClassTopicPerformance,
    DifficultyBreakdown,
    QuizStatistics,
    RepeatedAttemptInfo,
    ScoreHistoryPage,
    ScoreHistoryItem,
    StudentProgressRead,
    TeacherCourseProgressRead,
    TeacherStudentProgressPage,
    TeacherStudentProgressSummary,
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


def _topic_performance(
    activities: Sequence[quiz_service.ProgressAttemptActivity],
) -> list[TopicPerformance]:
    topic_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for activity in activities:
        for question in activity.questions:
            if question.topic:
                topic_counts[question.topic][0] += 1
                topic_counts[question.topic][1] += int(question.is_correct)
    return [
        TopicPerformance(
            topic=topic,
            questions_answered=counts[0],
            correct_answers=counts[1],
            incorrect_answers=counts[0] - counts[1],
            success_percent=_percent(counts[1], counts[0]),
        )
        for topic, counts in sorted(topic_counts.items())
    ]


def _score_history(activities: Sequence[quiz_service.ProgressAttemptActivity]) -> list[ScoreHistoryItem]:
    return [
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


def _build_student_progress(
    *, course_id: UUID, activities: Sequence[quiz_service.ProgressAttemptActivity], limit: int = 30,
    offset: int = 0,
) -> StudentProgressRead:
    answered = [question for item in activities for question in item.questions]
    correct_answers = sum(question.is_correct for question in answered)
    difficulty_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for activity in activities:
        for question in activity.questions:
            if question.difficulty in {"easy", "medium", "hard"}:
                difficulty_counts[question.difficulty][0] += 1
                difficulty_counts[question.difficulty][1] += int(question.is_correct)

    history = _score_history(activities)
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

    return StudentProgressRead(
        course_id=course_id,
        completed_attempts=len(activities),
        distinct_completed_quizzes=len(by_quiz),
        total_questions_answered=len(answered),
        correct_answers=correct_answers,
        incorrect_answers=len(answered) - correct_answers,
        topic_performance=_topic_performance(activities),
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
        practice_quiz_statistics=_statistics(activities, "practice"),
        official_quiz_statistics=_statistics(activities, "teacher"),
        repeated_attempt_information=repeated,
        recent_activity=list(reversed(history[-10:])),
    )


def _class_topics(
    activity_groups: Sequence[tuple[UUID, Sequence[quiz_service.ProgressAttemptActivity]]], mode: str,
) -> list[ClassTopicPerformance]:
    counts: dict[str, list[object]] = defaultdict(lambda: [0, 0, set()])
    for student_id, student_activities in activity_groups:
        for activity in student_activities:
            if activity.mode != mode:
                continue
            for question in activity.questions:
                if not question.topic:
                    continue
                row = counts[question.topic]
                row[0] = int(row[0]) + 1
                row[1] = int(row[1]) + int(question.is_correct)
                row[2].add(student_id)
    return [
        ClassTopicPerformance(
            topic=topic,
            answered_question_samples=int(row[0]),
            student_samples=len(row[2]),
            correct_answers=int(row[1]),
            incorrect_answers=int(row[0]) - int(row[1]),
            success_percent=_percent(int(row[1]), int(row[0])),
        )
        for topic, row in sorted(counts.items())
    ]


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
    return _build_student_progress(
        course_id=course_id, activities=activities, limit=limit, offset=offset
    )


async def get_teacher_course_progress(
    session: AsyncSession,
    *,
    course_id: UUID,
    identity: CurrentUser,
    limit: int = 20,
    offset: int = 0,
) -> TeacherCourseProgressRead:
    if "teacher" not in identity.roles:
        raise ProgressForbidden
    teacher = await session.scalar(select(User).where(User.keycloak_sub == identity.sub))
    if teacher is None:
        raise ProgressNotFound

    try:
        await course_service.get_teacher_owned_course(
            session, course_id=course_id, owner_user_id=teacher.id
        )
        roster_page, total = await course_service.list_course_students(
            session,
            course_id=course_id,
            identity=identity,
            owner_user_id=teacher.id,
            limit=100,
            offset=0,
        )
    except (
        course_service.CourseNotFoundError,
        course_service.EnrollmentCourseNotFoundError,
        course_service.CourseForbiddenError,
    ) as exc:
        raise ProgressNotFound from exc

    modes = {"practice": "practice", "official": "teacher"}
    totals: dict[str, dict[str, int]] = {
        mode: {
            "completed_attempts": 0,
            "distinct_quiz_student_completions": 0,
            "scored_attempts": 0,
            "students_with_scores": 0,
            "total_questions_answered": 0,
            "correct_answers": 0,
            "incorrect_answers": 0,
        }
        for mode in modes
    }
    student_averages: dict[str, list[Decimal]] = {mode: [] for mode in modes}
    grouped_activities: list[tuple[UUID, Sequence[quiz_service.ProgressAttemptActivity]]] = []
    student_items: list[TeacherStudentProgressSummary] = []
    students_with_completed_quizzes = 0
    roster_offset = 0
    roster_batch = list(roster_page)

    while roster_batch:
        user_ids = [user.id for _, user in roster_batch]
        activities_by_user = await quiz_service.get_course_progress_activities(
            session, course_id=course_id, user_ids=user_ids
        )
        for enrollment, user in roster_batch:
            absolute_index = roster_offset
            roster_offset += 1
            activities = activities_by_user.get(user.id, [])
            grouped_activities.append((user.id, activities))
            if activities:
                students_with_completed_quizzes += 1
            for mode, quiz_mode in modes.items():
                statistics = _statistics(activities, quiz_mode)
                mode_totals = totals[mode]
                mode_totals["completed_attempts"] += statistics.completed_attempts
                mode_totals["distinct_quiz_student_completions"] += statistics.distinct_completed_quizzes
                mode_totals["scored_attempts"] += statistics.scored_attempts
                mode_totals["total_questions_answered"] += statistics.total_questions_answered
                mode_totals["correct_answers"] += statistics.correct_answers
                mode_totals["incorrect_answers"] += statistics.incorrect_answers
                if statistics.average_score_percent is not None:
                    mode_totals["students_with_scores"] += 1
                    student_averages[mode].append(Decimal(str(statistics.average_score_percent)))

            if offset <= absolute_index < offset + limit:
                progress = _build_student_progress(
                    course_id=course_id, activities=activities, limit=10, offset=0
                )
                student_items.append(
                    TeacherStudentProgressSummary(
                        student_id=user.id,
                        display_name=user.display_name,
                        completed_attempts=progress.completed_attempts,
                        distinct_completed_quizzes=progress.distinct_completed_quizzes,
                        practice_quiz_statistics=progress.practice_quiz_statistics,
                        official_quiz_statistics=progress.official_quiz_statistics,
                        topic_performance=progress.topic_performance,
                        repeated_attempt_information=progress.repeated_attempt_information,
                        chronological_score_history=progress.chronological_score_history.items,
                    )
                )

        if roster_offset >= total:
            break
        try:
            next_page, _ = await course_service.list_course_students(
                session,
                course_id=course_id,
                identity=identity,
                owner_user_id=teacher.id,
                limit=100,
                offset=roster_offset,
            )
        except (
            course_service.CourseNotFoundError,
            course_service.EnrollmentCourseNotFoundError,
            course_service.CourseForbiddenError,
        ) as exc:
            raise ProgressNotFound from exc
        roster_batch = list(next_page)

    performance: dict[str, ClassModePerformance] = {}
    for mode in modes:
        mode_totals = totals[mode]
        averages = student_averages[mode]
        average = (
            sum(averages, Decimal(0)) / len(averages)
            if averages
            else None
        )
        if average is not None:
            average = average.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        performance[mode] = ClassModePerformance(
            **mode_totals,
            average_student_score_percent=average,
        )

    return TeacherCourseProgressRead(
        course_id=course_id,
        enrolled_student_count=total,
        students_with_completed_quizzes=students_with_completed_quizzes,
        class_performance=performance,
        practice_topic_performance=_class_topics(grouped_activities, modes["practice"]),
        official_topic_performance=_class_topics(grouped_activities, modes["official"]),
        students=TeacherStudentProgressPage(
            items=student_items,
            total=total,
            limit=limit,
            offset=offset,
        ),
    )

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


QuizModeValue = Literal["practice", "teacher"]


class QuizStatistics(BaseModel):
    completed_attempts: int
    distinct_completed_quizzes: int
    scored_attempts: int
    total_questions_answered: int
    correct_answers: int
    incorrect_answers: int
    average_score_percent: float | None


class TopicPerformance(BaseModel):
    topic: str
    questions_answered: int
    correct_answers: int
    incorrect_answers: int
    success_percent: float


class DifficultyBreakdown(BaseModel):
    difficulty: Literal["easy", "medium", "hard"]
    questions_answered: int
    correct_answers: int
    incorrect_answers: int
    success_percent: float


class ScoreHistoryItem(BaseModel):
    attempt_id: UUID
    quiz_id: UUID
    quiz_title: str
    mode: QuizModeValue
    started_at: datetime
    submitted_at: datetime
    score_points: int | None
    max_points: int | None
    score_percent: float | None


class ScoreHistoryPage(BaseModel):
    items: list[ScoreHistoryItem]
    total: int
    limit: int
    offset: int


class RepeatedAttemptInfo(BaseModel):
    quiz_id: UUID
    quiz_title: str
    mode: QuizModeValue
    completed_attempts: int
    latest_submitted_at: datetime
    latest_score_percent: float | None


class StudentProgressRead(BaseModel):
    course_id: UUID
    completed_attempts: int
    distinct_completed_quizzes: int
    total_questions_answered: int
    correct_answers: int
    incorrect_answers: int
    topic_performance: list[TopicPerformance]
    chronological_score_history: ScoreHistoryPage
    difficulty_breakdown: list[DifficultyBreakdown]
    practice_quiz_statistics: QuizStatistics
    official_quiz_statistics: QuizStatistics
    repeated_attempt_information: list[RepeatedAttemptInfo]
    recent_activity: list[ScoreHistoryItem]


class ClassModePerformance(BaseModel):
    completed_attempts: int
    distinct_quiz_student_completions: int
    scored_attempts: int
    students_with_scores: int
    average_student_score_percent: float | None
    total_questions_answered: int
    correct_answers: int
    incorrect_answers: int


class ClassTopicPerformance(BaseModel):
    topic: str
    answered_question_samples: int
    student_samples: int
    correct_answers: int
    incorrect_answers: int
    success_percent: float


class TeacherStudentProgressSummary(BaseModel):
    student_id: UUID
    display_name: str
    completed_attempts: int
    distinct_completed_quizzes: int
    practice_quiz_statistics: QuizStatistics
    official_quiz_statistics: QuizStatistics
    topic_performance: list[TopicPerformance]
    repeated_attempt_information: list[RepeatedAttemptInfo]
    chronological_score_history: list[ScoreHistoryItem]


class TeacherStudentProgressPage(BaseModel):
    items: list[TeacherStudentProgressSummary]
    total: int
    limit: int
    offset: int


class TeacherCourseProgressRead(BaseModel):
    course_id: UUID
    enrolled_student_count: int
    students_with_completed_quizzes: int
    class_performance: dict[Literal["practice", "official"], ClassModePerformance]
    practice_topic_performance: list[ClassTopicPerformance]
    official_topic_performance: list[ClassTopicPerformance]
    students: TeacherStudentProgressPage

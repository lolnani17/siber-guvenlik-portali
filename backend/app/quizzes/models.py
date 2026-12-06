from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Quiz(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "quizzes"
    __table_args__ = (
        CheckConstraint("mode IN ('teacher', 'practice')", name="ck_quizzes_mode"),
        CheckConstraint("status IN ('draft', 'published', 'archived')", name="ck_quizzes_status"),
        CheckConstraint(
            "answer_visibility IN ('after_submission', 'after_close', 'never')",
            name="ck_quizzes_answer_visibility",
        ),
        CheckConstraint("attempt_limit IS NULL OR attempt_limit > 0", name="ck_quizzes_attempt_limit"),
        CheckConstraint("difficulty IS NULL OR difficulty IN ('easy', 'medium', 'hard')", name="ck_quizzes_difficulty"),
        CheckConstraint(
            "generation_state IS NULL OR generation_state IN ('generating', 'ready', 'retryable', 'terminal')",
            name="ck_quizzes_generation_state",
        ),
        Index("ix_quizzes_course_status", "course_id", "status"),
        Index("ix_quizzes_practice_owner", "course_id", "created_by_user_id", "created_at"),
        UniqueConstraint("created_by_user_id", "generation_request_id", name="uq_quizzes_generation_request"),
    )

    course_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="teacher", server_default="teacher")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft", server_default="draft")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    answer_visibility: Mapped[str] = mapped_column(
        String(24), nullable=False, default="after_submission", server_default="after_submission"
    )
    opens_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # M1.5 generation idempotency and practice metadata; NULL on teacher quizzes.
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)
    difficulty: Mapped[str | None] = mapped_column(String(16), nullable=True)
    generation_request_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    generation_payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    generation_state: Mapped[str | None] = mapped_column(String(16), nullable=True)
    generation_error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    generation_retry_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    questions: Mapped[list["QuizQuestion"]] = relationship(
        back_populates="quiz", cascade="all, delete-orphan", order_by="QuizQuestion.position"
    )
    attempts: Mapped[list["QuizAttempt"]] = relationship(back_populates="quiz")


class QuizQuestion(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_questions"
    __table_args__ = (
        UniqueConstraint("quiz_id", "position", name="uq_quiz_questions_position"),
        CheckConstraint("position > 0", name="ck_quiz_questions_position"),
        CheckConstraint("difficulty IS NULL OR difficulty IN ('easy', 'medium', 'hard')", name="ck_quiz_questions_difficulty"),
        CheckConstraint("origin IN ('teacher', 'ai')", name="ck_quiz_questions_origin"),
        CheckConstraint(
            "approval_status IN ('not_required', 'pending', 'approved')",
            name="ck_quiz_questions_approval_status",
        ),
        Index("ix_quiz_questions_quiz_id", "quiz_id"),
    )

    quiz_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    correct_option_key: Mapped[str] = mapped_column(String(36), nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)
    difficulty: Mapped[str | None] = mapped_column(String(16), nullable=True)
    origin: Mapped[str] = mapped_column(String(16), nullable=False, default="teacher", server_default="teacher")
    approval_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="not_required", server_default="not_required"
    )
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    quiz: Mapped[Quiz] = relationship(back_populates="questions")
    options: Mapped[list["QuizOption"]] = relationship(
        back_populates="question", cascade="all, delete-orphan", order_by="QuizOption.position"
    )
    sources: Mapped[list["QuizQuestionSource"]] = relationship(
        back_populates="question", cascade="all, delete-orphan"
    )


class QuizOption(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_options"
    __table_args__ = (
        UniqueConstraint("question_id", "option_key", name="uq_quiz_options_key"),
        UniqueConstraint("question_id", "position", name="uq_quiz_options_position"),
        CheckConstraint("position BETWEEN 1 AND 4", name="ck_quiz_options_position"),
    )

    question_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quiz_questions.id", ondelete="CASCADE"), nullable=False
    )
    option_key: Mapped[str] = mapped_column(String(36), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    question: Mapped[QuizQuestion] = relationship(back_populates="options")


class QuizQuestionSource(Base):
    """Validated source metadata snapshot; content-module validation is an adapter concern."""

    __tablename__ = "quiz_question_sources"
    __table_args__ = (Index("ix_quiz_question_sources_question", "question_id"),)

    question_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quiz_questions.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    chunk_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    section: Mapped[str | None] = mapped_column(String(300), nullable=True)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)

    question: Mapped[QuizQuestion] = relationship(back_populates="sources")


class QuizAttempt(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (
        CheckConstraint("mode IN ('teacher', 'practice')", name="ck_quiz_attempts_mode"),
        CheckConstraint("status IN ('in_progress', 'submitted')", name="ck_quiz_attempts_status"),
        CheckConstraint("score_points IS NULL OR score_points >= 0", name="ck_quiz_attempts_score_nonnegative"),
        CheckConstraint("max_points IS NULL OR max_points > 0", name="ck_quiz_attempts_max_positive"),
        UniqueConstraint("user_id", "client_request_id", name="uq_quiz_attempts_request"),
        Index("ix_quiz_attempts_quiz_user", "quiz_id", "user_id"),
    )

    quiz_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quizzes.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    client_request_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="in_progress", server_default="in_progress")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_request_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    score_points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_points: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

    quiz: Mapped[Quiz] = relationship(back_populates="attempts")
    answers: Mapped[list["QuizAttemptAnswer"]] = relationship(
        back_populates="attempt", cascade="all, delete-orphan"
    )


class QuizAttemptAnswer(Base):
    __tablename__ = "quiz_attempt_answers"
    __table_args__ = (
        Index("ix_quiz_attempt_answers_attempt", "attempt_id"),
    )

    attempt_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quiz_attempts.id", ondelete="CASCADE"), primary_key=True
    )
    question_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quiz_questions.id", ondelete="RESTRICT"), primary_key=True
    )
    selected_option_key: Mapped[str] = mapped_column(String(36), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    attempt: Mapped[QuizAttempt] = relationship(back_populates="answers")

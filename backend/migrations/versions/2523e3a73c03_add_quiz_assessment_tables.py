"""add quiz assessment tables

Revision ID: 2523e3a73c03
Revises: 0006_message_feedback
Create Date: 2026-12-06 11:41:26.729142
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '2523e3a73c03'
down_revision: Union[str, None] = '0006_message_feedback'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "quizzes",
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), server_default="teacher", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="draft", nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("attempt_limit", sa.Integer(), nullable=True),
        sa.Column(
            "answer_visibility",
            sa.String(length=24),
            server_default="after_submission",
            nullable=False,
        ),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("mode IN ('teacher', 'practice')", name="ck_quizzes_mode"),
        sa.CheckConstraint("status IN ('draft', 'published', 'archived')", name="ck_quizzes_status"),
        sa.CheckConstraint(
            "answer_visibility IN ('after_submission', 'after_close', 'never')",
            name="ck_quizzes_answer_visibility",
        ),
        sa.CheckConstraint(
            "attempt_limit IS NULL OR attempt_limit > 0", name="ck_quizzes_attempt_limit"
        ),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_quizzes_course_status", "quizzes", ["course_id", "status"])

    op.create_table(
        "quiz_questions",
        sa.Column("quiz_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("correct_option_key", sa.String(length=36), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("origin", sa.String(length=16), server_default="teacher", nullable=False),
        sa.Column(
            "approval_status", sa.String(length=16), server_default="not_required", nullable=False
        ),
        sa.Column("approved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("position > 0", name="ck_quiz_questions_position"),
        sa.CheckConstraint("origin IN ('teacher', 'ai')", name="ck_quiz_questions_origin"),
        sa.CheckConstraint(
            "approval_status IN ('not_required', 'pending', 'approved')",
            name="ck_quiz_questions_approval_status",
        ),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["quiz_id"], ["quizzes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("quiz_id", "position", name="uq_quiz_questions_position"),
    )
    op.create_index("ix_quiz_questions_quiz_id", "quiz_questions", ["quiz_id"])

    op.create_table(
        "quiz_options",
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("option_key", sa.String(length=36), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("position BETWEEN 1 AND 4", name="ck_quiz_options_position"),
        sa.ForeignKeyConstraint(["question_id"], ["quiz_questions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("question_id", "option_key", name="uq_quiz_options_key"),
        sa.UniqueConstraint("question_id", "position", name="uq_quiz_options_position"),
    )

    op.create_table(
        "quiz_question_sources",
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("section", sa.String(length=300), nullable=True),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["question_id"], ["quiz_questions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("question_id", "document_id", "chunk_id"),
    )
    op.create_index(
        "ix_quiz_question_sources_question", "quiz_question_sources", ["question_id"]
    )

    op.create_table(
        "quiz_attempts",
        sa.Column("quiz_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("client_request_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="in_progress", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submission_request_id", sa.Uuid(), nullable=True),
        sa.Column("score_points", sa.Integer(), nullable=True),
        sa.Column("max_points", sa.Integer(), nullable=True),
        sa.Column("score_percent", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("mode IN ('teacher', 'practice')", name="ck_quiz_attempts_mode"),
        sa.CheckConstraint("status IN ('in_progress', 'submitted')", name="ck_quiz_attempts_status"),
        sa.CheckConstraint(
            "score_points IS NULL OR score_points >= 0", name="ck_quiz_attempts_score_nonnegative"
        ),
        sa.CheckConstraint("max_points IS NULL OR max_points > 0", name="ck_quiz_attempts_max_positive"),
        sa.ForeignKeyConstraint(["quiz_id"], ["quizzes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "client_request_id", name="uq_quiz_attempts_request"),
    )
    op.create_index("ix_quiz_attempts_quiz_user", "quiz_attempts", ["quiz_id", "user_id"])

    op.create_table(
        "quiz_attempt_answers",
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("question_id", sa.Uuid(), nullable=False),
        sa.Column("selected_option_key", sa.String(length=36), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["quiz_attempts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["question_id"], ["quiz_questions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("attempt_id", "question_id"),
    )
    op.create_index(
        "ix_quiz_attempt_answers_attempt", "quiz_attempt_answers", ["attempt_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_quiz_attempt_answers_attempt", table_name="quiz_attempt_answers")
    op.drop_table("quiz_attempt_answers")
    op.drop_index("ix_quiz_attempts_quiz_user", table_name="quiz_attempts")
    op.drop_table("quiz_attempts")
    op.drop_index("ix_quiz_question_sources_question", table_name="quiz_question_sources")
    op.drop_table("quiz_question_sources")
    op.drop_table("quiz_options")
    op.drop_index("ix_quiz_questions_quiz_id", table_name="quiz_questions")
    op.drop_table("quiz_questions")
    op.drop_index("ix_quizzes_course_status", table_name="quizzes")
    op.drop_table("quizzes")

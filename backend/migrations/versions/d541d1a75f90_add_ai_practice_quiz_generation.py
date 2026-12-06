"""add M1.5 AI practice quiz generation metadata

Revision ID: d541d1a75f90
Revises: 2523e3a73c03
Create Date: 2026-12-06
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d541d1a75f90"
down_revision: Union[str, None] = "2523e3a73c03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("quizzes", sa.Column("topic", sa.String(length=200), nullable=True))
    op.add_column("quizzes", sa.Column("difficulty", sa.String(length=16), nullable=True))
    op.add_column("quizzes", sa.Column("generation_request_id", sa.Uuid(), nullable=True))
    op.add_column("quizzes", sa.Column("generation_payload_hash", sa.String(length=64), nullable=True))
    op.add_column("quizzes", sa.Column("generation_state", sa.String(length=16), nullable=True))
    op.add_column("quizzes", sa.Column("generation_error_code", sa.String(length=48), nullable=True))
    op.add_column("quizzes", sa.Column("generation_retry_after", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint(
        "uq_quizzes_generation_request", "quizzes", ["created_by_user_id", "generation_request_id"]
    )
    op.create_check_constraint(
        "ck_quizzes_difficulty", "quizzes", "difficulty IS NULL OR difficulty IN ('easy', 'medium', 'hard')"
    )
    op.create_check_constraint(
        "ck_quizzes_generation_state",
        "quizzes",
        "generation_state IS NULL OR generation_state IN ('generating', 'ready', 'retryable', 'terminal')",
    )
    op.create_index(
        "ix_quizzes_practice_owner", "quizzes", ["course_id", "created_by_user_id", "created_at"]
    )
    op.add_column("quiz_questions", sa.Column("topic", sa.String(length=200), nullable=True))
    op.add_column("quiz_questions", sa.Column("difficulty", sa.String(length=16), nullable=True))
    op.create_check_constraint(
        "ck_quiz_questions_difficulty",
        "quiz_questions",
        "difficulty IS NULL OR difficulty IN ('easy', 'medium', 'hard')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_quiz_questions_difficulty", "quiz_questions", type_="check")
    op.drop_column("quiz_questions", "difficulty")
    op.drop_column("quiz_questions", "topic")
    op.drop_index("ix_quizzes_practice_owner", table_name="quizzes")
    op.drop_constraint("ck_quizzes_generation_state", "quizzes", type_="check")
    op.drop_constraint("ck_quizzes_difficulty", "quizzes", type_="check")
    op.drop_constraint("uq_quizzes_generation_request", "quizzes", type_="unique")
    op.drop_column("quizzes", "generation_retry_after")
    op.drop_column("quizzes", "generation_error_code")
    op.drop_column("quizzes", "generation_state")
    op.drop_column("quizzes", "generation_payload_hash")
    op.drop_column("quizzes", "generation_request_id")
    op.drop_column("quizzes", "difficulty")
    op.drop_column("quizzes", "topic")

"""AI rubric suggestions for teachers, kept apart from grades (M3 follow-up)

Revision ID: 0008_assignment_ai
Revises: 0007_assignments
Create Date: 2026-12-07
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_assignment_ai"
down_revision: Union[str, None] = "0007_assignments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assignment_ai_suggestions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("criteria", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("total_points", sa.Integer(), nullable=True),
        sa.Column("overall_rationale", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=48), nullable=True),
        sa.Column("model", sa.String(length=200), nullable=True),
        sa.Column("prompt_version", sa.String(length=32), nullable=True),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("state IN ('suggested', 'failed')", name="ck_assignment_ai_suggestions_state"),
        sa.CheckConstraint(
            "state = 'failed' OR (criteria IS NOT NULL AND total_points IS NOT NULL)",
            name="ck_assignment_ai_suggestions_suggested",
        ),
        sa.ForeignKeyConstraint(["submission_id"], ["assignment_submissions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_assignment_ai_suggestions_submission", "assignment_ai_suggestions", ["submission_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_assignment_ai_suggestions_submission", table_name="assignment_ai_suggestions")
    op.drop_table("assignment_ai_suggestions")

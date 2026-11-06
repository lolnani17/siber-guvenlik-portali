"""Add student feedback (helpful / not helpful) to tutor answers.

Revision ID: 0006_message_feedback
Revises: 0005_content
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_message_feedback"
down_revision: str | None = "0005_content"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tutor_messages", sa.Column("feedback", sa.SmallInteger(), nullable=True))
    op.add_column(
        "tutor_messages", sa.Column("feedback_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        "ck_tutor_messages_feedback", "tutor_messages",
        "feedback IS NULL OR (feedback IN (-1, 1) AND role = 'assistant')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_tutor_messages_feedback", "tutor_messages", type_="check")
    op.drop_column("tutor_messages", "feedback_at")
    op.drop_column("tutor_messages", "feedback")

"""Add private AI tutor conversations and messages.

Revision ID: 0004_tutor_conversations
Revises: 0003_course_owner
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_tutor_conversations"
down_revision = "0003_course_owner"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tutor_conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=True),
        sa.Column("next_turn_index", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("next_turn_index > 0", name="ck_tutor_conversations_next_turn_positive"),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tutor_conversations_user_last_message", "tutor_conversations", ["user_id", "last_message_at"])
    op.create_index("ix_tutor_conversations_course_id", "tutor_conversations", ["course_id"])
    op.create_table(
        "tutor_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("client_request_id", sa.Uuid(), nullable=True),
        sa.Column("source_found", sa.Boolean(), nullable=True),
        sa.Column("citations", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("is_mock", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("retryable", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("generation_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("tokens_in", sa.Integer(), nullable=True),
        sa.Column("tokens_out", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_tutor_messages_role"),
        sa.CheckConstraint("status IN ('pending', 'completed', 'failed')", name="ck_tutor_messages_status"),
        sa.CheckConstraint("mode IS NULL OR mode IN ('explain_topic', 'answer_question', 'practice_question')", name="ck_tutor_messages_mode"),
        sa.CheckConstraint("turn_index > 0", name="ck_tutor_messages_turn_positive"),
        sa.CheckConstraint("attempt_count >= 0", name="ck_tutor_messages_attempt_nonnegative"),
        sa.ForeignKeyConstraint(["conversation_id"], ["tutor_conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conversation_id", "turn_index", "role", name="uq_tutor_messages_conversation_turn_role"),
    )
    op.create_index("uq_tutor_messages_client_request_id", "tutor_messages", ["client_request_id"], unique=True, postgresql_where=sa.text("client_request_id IS NOT NULL"))
    op.create_index("ix_tutor_messages_conversation_created", "tutor_messages", ["conversation_id", "created_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_tutor_messages_conversation_created", table_name="tutor_messages")
    op.drop_index("uq_tutor_messages_client_request_id", table_name="tutor_messages")
    op.drop_table("tutor_messages")
    op.drop_index("ix_tutor_conversations_course_id", table_name="tutor_conversations")
    op.drop_index("ix_tutor_conversations_user_last_message", table_name="tutor_conversations")
    op.drop_table("tutor_conversations")

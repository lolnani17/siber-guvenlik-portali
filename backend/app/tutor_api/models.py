from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TutorConversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tutor_conversations"
    __table_args__ = (
        CheckConstraint("next_turn_index > 0", name="ck_tutor_conversations_next_turn_positive"),
        Index("ix_tutor_conversations_user_last_message", "user_id", "last_message_at"),
        Index("ix_tutor_conversations_course_id", "course_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    next_turn_index: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    messages: Mapped[list["TutorMessage"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class TutorMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tutor_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_tutor_messages_role"),
        CheckConstraint(
            "feedback IS NULL OR (feedback IN (-1, 1) AND role = 'assistant')",
            name="ck_tutor_messages_feedback",
        ),
        CheckConstraint(
            "status IN ('pending', 'completed', 'failed')",
            name="ck_tutor_messages_status",
        ),
        CheckConstraint(
            "mode IS NULL OR mode IN ('explain_topic', 'answer_question', 'practice_question')",
            name="ck_tutor_messages_mode",
        ),
        CheckConstraint("turn_index > 0", name="ck_tutor_messages_turn_positive"),
        CheckConstraint("attempt_count >= 0", name="ck_tutor_messages_attempt_nonnegative"),
        UniqueConstraint(
            "conversation_id", "turn_index", "role", name="uq_tutor_messages_conversation_turn_role"
        ),
        Index(
            "uq_tutor_messages_client_request_id",
            "client_request_id",
            unique=True,
            postgresql_where=text("client_request_id IS NOT NULL"),
        ),
        Index("ix_tutor_messages_conversation_created", "conversation_id", "created_at", "id"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tutor_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    client_request_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    source_found: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    citations: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    is_mock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    retryable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    # Student's verdict on an answer: 1 helpful, -1 not helpful, None not rated.
    feedback: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    generation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_out: Mapped[int | None] = mapped_column(Integer, nullable=True)

    conversation: Mapped[TutorConversation] = relationship(back_populates="messages")

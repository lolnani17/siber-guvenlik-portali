from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TutorMode(StrEnum):
    EXPLAIN_TOPIC = "explain_topic"
    ANSWER_QUESTION = "answer_question"
    PRACTICE_QUESTION = "practice_question"


class TutorRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class GenerationStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class TutorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ConversationCreate(TutorRequest):
    course_id: UUID
    title: str | None = Field(default=None, min_length=1, max_length=120)


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    course_id: UUID
    title: str | None
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime | None


class ConversationList(BaseModel):
    items: list[ConversationRead]
    total: int
    limit: int
    offset: int


class MessageCreate(TutorRequest):
    client_request_id: UUID
    mode: TutorMode
    content: str = Field(min_length=1, max_length=100_000)

    @field_validator("content")
    @classmethod
    def validate_nonblank_content(cls, value: str) -> str:
        content = value.strip()
        if not content:
            raise ValueError("Message content cannot be blank.")
        return content


class SourceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID
    chunk_id: UUID
    title: str = Field(min_length=1, max_length=300)
    section: str | None = Field(default=None, max_length=300)
    page: int | None = Field(default=None, ge=1)


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    turn_index: int
    role: TutorRole
    mode: TutorMode | None
    content: str | None
    status: GenerationStatus
    source_found: bool | None = None
    citations: list[SourceReference] = Field(default_factory=list)
    is_mock: bool = False
    error_code: str | None = None
    retryable: bool = False
    feedback: int | None = None
    created_at: datetime


class FeedbackUpdate(BaseModel):
    """1 = helpful, -1 = not helpful, null = take the rating back."""

    model_config = ConfigDict(extra="forbid")

    rating: Literal[-1, 1] | None

    @field_validator("rating", mode="before")
    @classmethod
    def reject_booleans(cls, value: object) -> object:
        # True == 1 in Python, so the Literal alone would accept {"rating": true}.
        if isinstance(value, bool):
            raise ValueError("rating must be 1, -1 or null")
        return value


class ConversationMessages(BaseModel):
    conversation_id: UUID
    items: list[MessageRead]
    limit: int
    next_before_id: UUID | None


class MessageSendResponse(BaseModel):
    conversation_id: UUID
    request_id: UUID
    user_message: MessageRead
    assistant_message: MessageRead


class MessagePendingResponse(BaseModel):
    conversation_id: UUID
    request_id: UUID
    user_message_id: UUID
    assistant_message_id: UUID
    status: GenerationStatus = GenerationStatus.PENDING
    poll_url: str


class ProblemDetails(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    code: str
    instance: str | None = None

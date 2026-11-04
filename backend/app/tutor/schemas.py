from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """Every field comes from the retrieved chunk, never from model output (contract §07)."""

    index: int
    document_id: UUID
    chunk_id: UUID
    title: str
    page: int
    page_end: int


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    course_id: UUID | None = None
    # Earlier turns kept by the client; the server stores no conversation (decision K4).
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)


class TutorAnswer(BaseModel):
    answer: str
    citations: list[Citation]
    source_found: bool
    model: str | None = None
    prompt_version: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    latency_ms: int | None = None

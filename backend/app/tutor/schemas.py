from uuid import UUID

from pydantic import BaseModel


class Citation(BaseModel):
    """Every field but ``index`` comes from the retrieved chunk, never from model output.
    ``index`` is the [n] mark the answer text uses for this source."""

    index: int
    document_id: UUID
    chunk_id: UUID
    title: str
    page: int
    page_end: int


class TutorAnswer(BaseModel):
    answer: str
    citations: list[Citation]
    source_found: bool
    model: str | None = None
    prompt_version: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    latency_ms: int | None = None

"""Stable in-process contract for Developer A's tutor implementation."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.tutor_api.schemas import SourceReference, TutorMode


@dataclass(frozen=True)
class VerifiedCourseContext:
    course_id: UUID
    code: str
    term: str
    title: str


@dataclass(frozen=True)
class ContextMessage:
    role: str
    content: str


@dataclass(frozen=True)
class TutorGenerationRequest:
    conversation_id: UUID
    client_request_id: UUID
    course: VerifiedCourseContext
    mode: TutorMode
    message: str
    history: tuple[ContextMessage, ...]
    context_budget_chars: int


@dataclass(frozen=True)
class TutorGenerationResult:
    answer: str
    source_found: bool
    citations: tuple[SourceReference, ...] = ()
    tokens_in: int | None = None
    tokens_out: int | None = None
    is_mock: bool = False


class TutorProviderUnavailable(Exception):
    pass


class TutorProviderError(Exception):
    """Provider returned an invalid result or an upstream generation error."""


class TutorProviderRateLimited(Exception):
    def __init__(self, retry_after: int = 30) -> None:
        self.retry_after = retry_after


class TutorProviderTimeout(Exception):
    pass


class TutorProvider(Protocol):
    async def generate(self, request: TutorGenerationRequest) -> TutorGenerationResult: ...


class TutorEventSink(Protocol):
    async def record(self, event_type: str, attributes: dict[str, str | int | bool]) -> None: ...

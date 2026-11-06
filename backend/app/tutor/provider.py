"""Developer A's RAG tutor behind Developer B's ``TutorProvider`` port (tutor_api/ports.py).

tutor_api owns HTTP, conversations, course access and quotas; this adapter only retrieves
course sources and writes a cited answer. tutor_api closes its transaction before calling
``generate``, so retrieval opens its own short read-only session.
"""

from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.llm.gateway import LLMError
from app.tutor import service
from app.tutor_api.ports import (
    TutorGenerationRequest,
    TutorGenerationResult,
    TutorProviderUnavailable,
)
from app.tutor_api.schemas import SourceReference


class RagTutorProvider:
    def __init__(
        self,
        session_factory: Callable[[], AsyncSession],
        settings: Settings | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def generate(self, request: TutorGenerationRequest) -> TutorGenerationResult:
        settings = self._settings or get_settings()
        history = [{"role": turn.role, "content": turn.content} for turn in request.history]
        try:
            async with self._session_factory() as session:
                answer = await service.answer_question(
                    session,
                    request.message,
                    course_id=request.course.course_id,
                    history=history,
                    mode=request.mode.value,
                    settings=settings,
                )
        except LLMError as exc:
            # Every configured model (and the embedding model) failed; the student may retry.
            raise TutorProviderUnavailable from exc

        return TutorGenerationResult(
            answer=answer.answer,
            source_found=answer.source_found,
            citations=tuple(
                SourceReference(
                    document_id=citation.document_id,
                    chunk_id=citation.chunk_id,
                    title=citation.title[:300],
                    page=citation.page,
                )
                for citation in answer.citations
            ),
            tokens_in=answer.tokens_in,
            tokens_out=answer.tokens_out,
        )

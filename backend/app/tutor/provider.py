"""Developer A's RAG tutor behind Developer B's ``TutorProvider`` port (tutor_api/ports.py).

tutor_api owns HTTP, conversations, course access and quotas; this adapter only retrieves
course sources and writes a cited answer. tutor_api closes its transaction before calling
``generate``, so retrieval opens its own short read-only session, which is closed again
before the model is called.
"""

from collections.abc import Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.llm.gateway import LLMError, LLMOutcomeUnknown, LLMRateLimited, LLMTimeout
from app.tutor import service
from app.tutor_api.ports import (
    TutorGenerationRequest,
    TutorGenerationResult,
    TutorProviderError,
    TutorProviderRateLimited,
    TutorProviderTimeout,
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
                sources = await service.retrieve_sources(
                    session,
                    request.message,
                    course_id=request.course.course_id,
                    history=history,
                    settings=settings,
                )
            answer = await service.generate_answer(
                request.message,
                sources,
                history=history,
                mode=request.mode.value,
                settings=settings,
            )
        except LLMTimeout as exc:
            # The upstream result is unknown, so tutor_api must not dispatch this ID again.
            raise TutorProviderTimeout from exc
        except LLMOutcomeUnknown as exc:
            # Same reason. tutor_api stores this as a terminal, non-retryable failure (502).
            raise TutorProviderError("outcome_unknown") from exc
        except LLMRateLimited as exc:
            raise TutorProviderRateLimited(exc.retry_after) from exc
        except LLMError as exc:
            # Every configured model failed for certain, so nothing was generated; retry is safe.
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

from contextlib import asynccontextmanager
from uuid import uuid4

import pytest

from app.llm.gateway import LLMError, LLMOutcomeUnknown, LLMRateLimited, LLMTimeout
from app.tutor import provider as provider_module
from app.tutor.provider import RagTutorProvider
from app.tutor.schemas import Citation, TutorAnswer
from app.tutor_api.ports import (
    ContextMessage,
    TutorGenerationRequest,
    TutorProviderError,
    TutorProviderRateLimited,
    TutorProviderTimeout,
    TutorProviderUnavailable,
    VerifiedCourseContext,
)
from app.tutor_api.schemas import TutorMode


@asynccontextmanager
async def _session():
    yield "session"


def _request(mode=TutorMode.EXPLAIN_TOPIC):
    return TutorGenerationRequest(
        conversation_id=uuid4(),
        client_request_id=uuid4(),
        course=VerifiedCourseContext(course_id=uuid4(), code="SG101", term="2026G", title="Siber"),
        mode=mode,
        message="Phishing nedir?",
        history=(ContextMessage(role="user", content="Merhaba"),),
        context_budget_chars=20_000,
    )


def _stub(monkeypatch, retrieve=None, generate=None):
    async def retrieve_sources(*_args, **_kwargs):
        return []

    async def generate_answer(*_args, **_kwargs):
        return TutorAnswer(answer="yok", citations=[], source_found=False)

    monkeypatch.setattr(provider_module.service, "retrieve_sources", retrieve or retrieve_sources)
    monkeypatch.setattr(provider_module.service, "generate_answer", generate or generate_answer)


@pytest.mark.anyio
async def test_generate_scopes_retrieval_to_the_verified_course(monkeypatch):
    request = _request()
    citation = Citation(
        index=1, document_id=uuid4(), chunk_id=uuid4(), title="NIST", page=44, page_end=45
    )
    seen = {}

    async def retrieve(session, question, **kwargs):
        seen.update(kwargs, session=session, question=question)
        return ["kaynak"]

    async def generate(question, sources, **kwargs):
        seen.update(kwargs, sources=sources)
        return TutorAnswer(
            answer="Oltalama [1].", citations=[citation], source_found=True, tokens_in=9, tokens_out=3
        )

    _stub(monkeypatch, retrieve, generate)
    result = await RagTutorProvider(_session).generate(request)

    assert seen["session"] == "session" and seen["question"] == "Phishing nedir?"
    assert seen["course_id"] == request.course.course_id
    assert seen["sources"] == ["kaynak"]
    assert seen["mode"] == "explain_topic"
    assert seen["history"] == [{"role": "user", "content": "Merhaba"}]
    assert result.answer == "Oltalama [1]." and result.source_found is True
    [reference] = result.citations
    assert (reference.document_id, reference.chunk_id) == (citation.document_id, citation.chunk_id)
    assert (reference.title, reference.page) == ("NIST", 44)
    assert (result.tokens_in, result.tokens_out, result.is_mock) == (9, 3, False)


@pytest.mark.anyio
async def test_database_session_is_closed_before_the_model_is_called(monkeypatch):
    open_sessions = []

    @asynccontextmanager
    async def tracked_session():
        open_sessions.append("session")
        try:
            yield "session"
        finally:
            open_sessions.pop()

    async def generate(*_args, **_kwargs):
        assert open_sessions == []
        return TutorAnswer(answer="yok", citations=[], source_found=False)

    _stub(monkeypatch, generate=generate)
    await RagTutorProvider(tracked_session).generate(_request())


@pytest.mark.anyio
async def test_not_found_has_no_citations(monkeypatch):
    # tutor_api rejects results where source_found disagrees with the citation list.
    _stub(monkeypatch)
    result = await RagTutorProvider(_session).generate(_request())

    assert result.source_found is False and result.citations == ()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (LLMError("all models failed"), TutorProviderUnavailable),
        (LLMTimeout("too slow"), TutorProviderTimeout),
        (LLMOutcomeUnknown("connection dropped"), TutorProviderError),
        (LLMRateLimited(12), TutorProviderRateLimited),
    ],
)
async def test_model_failures_map_to_the_typed_provider_errors(monkeypatch, raised, expected):
    async def generate(*_args, **_kwargs):
        raise raised

    _stub(monkeypatch, generate=generate)
    with pytest.raises(expected) as caught:
        await RagTutorProvider(_session).generate(_request())
    if expected is TutorProviderRateLimited:
        assert caught.value.retry_after == 12


@pytest.mark.anyio
async def test_embedding_timeout_during_retrieval_is_a_timeout_too(monkeypatch):
    async def retrieve(*_args, **_kwargs):
        raise LLMTimeout("embedding too slow")

    _stub(monkeypatch, retrieve)
    with pytest.raises(TutorProviderTimeout):
        await RagTutorProvider(_session).generate(_request())


def test_rag_mode_installs_the_provider(monkeypatch):
    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("TUTOR_PROVIDER_MODE", "rag")
    get_settings.cache_clear()
    try:
        assert isinstance(create_app().state.tutor_provider, RagTutorProvider)
    finally:
        get_settings.cache_clear()

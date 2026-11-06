from contextlib import asynccontextmanager
from uuid import uuid4

import pytest

from app.llm.gateway import LLMError
from app.tutor import provider as provider_module
from app.tutor.provider import RagTutorProvider
from app.tutor.schemas import Citation, TutorAnswer
from app.tutor_api.ports import (
    ContextMessage,
    TutorGenerationRequest,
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


@pytest.mark.anyio
async def test_generate_scopes_retrieval_to_the_verified_course(monkeypatch):
    request = _request()
    citation = Citation(
        index=1, document_id=uuid4(), chunk_id=uuid4(), title="NIST", page=44, page_end=45
    )
    seen = {}

    async def answer_question(session, question, **kwargs):
        seen.update(kwargs, session=session, question=question)
        return TutorAnswer(
            answer="Oltalama [1].", citations=[citation], source_found=True, tokens_in=9, tokens_out=3
        )

    monkeypatch.setattr(provider_module.service, "answer_question", answer_question)
    result = await RagTutorProvider(_session).generate(request)

    assert seen["session"] == "session" and seen["question"] == "Phishing nedir?"
    assert seen["course_id"] == request.course.course_id
    assert seen["mode"] == "explain_topic"
    assert seen["history"] == [{"role": "user", "content": "Merhaba"}]
    assert result.answer == "Oltalama [1]." and result.source_found is True
    [reference] = result.citations
    assert (reference.chunk_id, reference.page) == (citation.chunk_id, 44)
    assert (result.tokens_in, result.tokens_out, result.is_mock) == (9, 3, False)


@pytest.mark.anyio
async def test_not_found_has_no_citations(monkeypatch):
    # tutor_api rejects results where source_found disagrees with the citation list.
    async def answer_question(*_args, **_kwargs):
        return TutorAnswer(answer="Ders kaynaklarında bu konuda bilgi bulamadım.", citations=[],
                           source_found=False)

    monkeypatch.setattr(provider_module.service, "answer_question", answer_question)
    result = await RagTutorProvider(_session).generate(_request())

    assert result.source_found is False and result.citations == ()


@pytest.mark.anyio
async def test_model_outage_is_reported_as_unavailable(monkeypatch):
    async def answer_question(*_args, **_kwargs):
        raise LLMError("all models failed")

    monkeypatch.setattr(provider_module.service, "answer_question", answer_question)
    with pytest.raises(TutorProviderUnavailable):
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

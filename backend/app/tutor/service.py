import re
from collections.abc import AsyncIterator
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.content import service as content_service
from app.content.parsing import clean_text
from app.content.service import RetrievedChunk
from app.core.config import Settings, get_settings
from app.llm import gateway
from app.tutor.schemas import Citation, TutorAnswer

PROMPT_VERSION = "v2"
NOT_FOUND_ANSWER = "Ders kaynaklarında bu konuda bilgi bulamadım."
MAX_HISTORY_MESSAGES = 6
# Short follow-ups ("daha detaylı anlat") carry no topic of their own, so retrieval
# borrows the previous user question for them.
FOLLOW_UP_MAX_WORDS = 8
# Small models also write "[1, 2]" although the prompt asks for "[1][2]".
_CITATION_MARK = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]")
# Delimiters must not be forgeable from inside the data they wrap.
_DELIMITER_TAG = re.compile(r"</?\s*(kaynaklar|kaynak|soru)\b[^>]*>", re.IGNORECASE)


def _neutralize(text: str) -> str:
    return _DELIMITER_TAG.sub(" ", clean_text(text))


def build_messages(
    question: str,
    sources: list[RetrievedChunk],
    history: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    prompt = gateway.load_prompt("tutor", PROMPT_VERSION)
    blocks = [
        f'<kaynak no="{index}" baslik="{_neutralize(source.title)}" sayfa="{source.page_start}">\n'
        f"{_neutralize(source.content)}\n</kaynak>"
        for index, source in enumerate(sources, start=1)
    ]
    user_content = (
        "<kaynaklar>\n" + "\n".join(blocks) + "\n</kaynaklar>\n\n"
        f"<soru>\n{_neutralize(question)}\n</soru>"
    )
    messages = [{"role": "system", "content": prompt.text}]
    for turn in (history or [])[-MAX_HISTORY_MESSAGES:]:
        if turn.get("role") in {"user", "assistant"}:
            # Old [n] marks point at an earlier source list and would be misread as current ones.
            content = _CITATION_MARK.sub("", _neutralize(turn.get("content", "")))
            messages.append({"role": turn["role"], "content": content})
    messages.append({"role": "user", "content": user_content})
    return messages


def retrieval_query(question: str, history: list[dict[str, str]] | None = None) -> str:
    if len(question.split()) > FOLLOW_UP_MAX_WORDS:
        return question
    previous = [turn.get("content", "") for turn in history or [] if turn.get("role") == "user"]
    return f"{previous[-1]} {question}" if previous else question


def extract_citations(answer: str, sources: list[RetrievedChunk]) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[int] = set()
    indexes = [int(n) for match in _CITATION_MARK.finditer(answer) for n in match.group(1).split(",")]
    for index in indexes:
        if index in seen or not 1 <= index <= len(sources):
            continue  # numbers the model invented are dropped, never shown to students
        seen.add(index)
        source = sources[index - 1]
        citations.append(
            Citation(
                index=index,
                document_id=source.document_id,
                chunk_id=source.chunk_id,
                title=source.title,
                page=source.page_start,
                page_end=source.page_end,
            )
        )
    return citations


async def retrieve_sources(
    session: AsyncSession,
    question: str,
    *,
    course_id: UUID | None = None,
    history: list[dict[str, str]] | None = None,
    settings: Settings | None = None,
) -> list[RetrievedChunk]:
    settings = settings or get_settings()
    retrieved = await content_service.search(
        session, retrieval_query(question, history), course_id=course_id, settings=settings
    )
    return [chunk for chunk in retrieved if chunk.similarity >= settings.rag_min_similarity]


def finalize(completion: gateway.Completion, sources: list[RetrievedChunk]) -> TutorAnswer:
    citations = extract_citations(completion.text, sources)
    # An answer that cites nothing is unverifiable, so students get the refusal instead.
    return TutorAnswer(
        answer=completion.text if citations else NOT_FOUND_ANSWER,
        citations=citations,
        source_found=bool(citations),
        model=completion.model,
        prompt_version=completion.prompt_version,
        tokens_in=completion.tokens_in,
        tokens_out=completion.tokens_out,
        latency_ms=completion.latency_ms,
    )


def not_found_answer() -> TutorAnswer:
    return TutorAnswer(answer=NOT_FOUND_ANSWER, citations=[], source_found=False)


async def answer_question(
    session: AsyncSession,
    question: str,
    *,
    course_id: UUID | None = None,
    history: list[dict[str, str]] | None = None,
    settings: Settings | None = None,
) -> TutorAnswer:
    settings = settings or get_settings()
    sources = await retrieve_sources(
        session, question, course_id=course_id, history=history, settings=settings
    )
    if not sources:
        # Nothing relevant in the course material: answer without spending an LLM call.
        return not_found_answer()

    completion = await gateway.complete(
        build_messages(question, sources, history),
        "tutor",
        prompt_version=PROMPT_VERSION,
        settings=settings,
    )
    return finalize(completion, sources)


async def stream_answer(
    question: str,
    sources: list[RetrievedChunk],
    *,
    history: list[dict[str, str]] | None = None,
    settings: Settings | None = None,
) -> AsyncIterator[dict]:
    """Events for the UI: ``delta`` while the model writes, then exactly one ``done`` whose
    answer is authoritative (it may replace the streamed text with the refusal)."""
    if not sources:
        yield {"event": "done", "data": not_found_answer().model_dump(mode="json")}
        return
    async for item in gateway.stream(
        build_messages(question, sources, history),
        "tutor",
        prompt_version=PROMPT_VERSION,
        settings=settings,
    ):
        if isinstance(item, gateway.Completion):
            yield {"event": "done", "data": finalize(item, sources).model_dump(mode="json")}
        else:
            yield {"event": "delta", "data": {"text": item}}

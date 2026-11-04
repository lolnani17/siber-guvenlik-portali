import re
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.content import service as content_service
from app.content.parsing import clean_text
from app.content.service import RetrievedChunk
from app.core.config import Settings, get_settings
from app.llm import gateway
from app.tutor.schemas import Citation, TutorAnswer

PROMPT_VERSION = "v1"
NOT_FOUND_ANSWER = "Ders kaynaklarında bu konuda bilgi bulamadım."
MAX_HISTORY_MESSAGES = 6
_CITATION_MARK = re.compile(r"\[(\d{1,2})\]")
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
            messages.append({"role": turn["role"], "content": _neutralize(turn.get("content", ""))})
    messages.append({"role": "user", "content": user_content})
    return messages


def extract_citations(answer: str, sources: list[RetrievedChunk]) -> list[Citation]:
    citations: list[Citation] = []
    seen: set[int] = set()
    for match in _CITATION_MARK.finditer(answer):
        index = int(match.group(1))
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


async def answer_question(
    session: AsyncSession,
    question: str,
    *,
    course_id: UUID | None = None,
    history: list[dict[str, str]] | None = None,
    settings: Settings | None = None,
) -> TutorAnswer:
    settings = settings or get_settings()
    retrieved = await content_service.search(
        session, question, course_id=course_id, settings=settings
    )
    sources = [chunk for chunk in retrieved if chunk.similarity >= settings.rag_min_similarity]
    if not sources:
        # Nothing relevant in the course material: answer without spending an LLM call.
        return TutorAnswer(answer=NOT_FOUND_ANSWER, citations=[], source_found=False)

    completion = await gateway.complete(
        build_messages(question, sources, history),
        "tutor",
        prompt_version=PROMPT_VERSION,
        settings=settings,
    )
    citations = extract_citations(completion.text, sources)
    not_found = NOT_FOUND_ANSWER.rstrip(".") in completion.text and not citations
    return TutorAnswer(
        answer=NOT_FOUND_ANSWER if not_found else completion.text,
        citations=citations,
        source_found=bool(citations),
        model=completion.model,
        prompt_version=completion.prompt_version,
        tokens_in=completion.tokens_in,
        tokens_out=completion.tokens_out,
        latency_ms=completion.latency_ms,
    )

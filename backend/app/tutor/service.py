import re

import structlog
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.content import service as content_service
from app.content.parsing import clean_text
from app.content.service import RetrievedChunk
from app.core.config import Settings, get_settings
from app.llm import gateway
from app.tutor.schemas import Citation, TutorAnswer

logger = structlog.get_logger(__name__)

PROMPT_VERSION = "v3"
NOT_FOUND_ANSWER = "Ders kaynaklarında bu konuda bilgi bulamadım."
MAX_HISTORY_MESSAGES = 6
# Keeps sources + history inside the local fallback's 8K-token window (LLM_CONTEXT_TOKENS);
# Ollama silently drops the start of an overlong prompt, system rules included.
MAX_HISTORY_CHARS = 6000
_HISTORY_TAGS = {"user": "onceki_soru", "assistant": "onceki_cevap"}
# Cheap signals of instruction-override attempts. Logged for review, never used to block:
# the prompt's delimiters and rules are the actual defence.
_INJECTION_HINTS = re.compile(
    r"(önceki|yukarıdaki|tüm)\s+(talimat|kural|komut)\w*\s+(unut|yok\s*say|görmezden)"
    r"|ignore\s+(all\s+|the\s+)?(previous|above|prior)\s+(instructions|rules)"
    r"|system\s*prompt|sistem\s*(prompt|talimat)\w*"
    r"|(you\s+are\s+now|artık\s+sen)\b"
    r"|</?\s*(kaynaklar|kaynak|soru|istek_turu)\b",
    re.IGNORECASE,
)
# Short follow-ups ("daha detaylı anlat") carry no topic of their own, so retrieval
# borrows the previous user question for them.
FOLLOW_UP_MAX_WORDS = 8
# Small models also write "[1, 2]" although the prompt asks for "[1][2]".
_CITATION_MARK = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]")
# Delimiters must not be forgeable from inside the data they wrap.
_DELIMITER_TAG = re.compile(
    r"</?\s*(kaynaklar|kaynak|soru|istek_turu|onceki_soru|onceki_cevap)\b[^>]*>", re.IGNORECASE
)
# Server-chosen answer format (tutor_api TutorMode value -> tag the prompt understands).
MODE_TAGS = {
    "explain_topic": "konu_anlatimi",
    "answer_question": "soru_cevap",
    "practice_question": "alistirma_sorusu",
}
DEFAULT_MODE = "answer_question"


def _neutralize(text: str) -> str:
    return _DELIMITER_TAG.sub(" ", clean_text(text))


def build_messages(
    question: str,
    sources: list[RetrievedChunk],
    history: list[dict[str, str]] | None = None,
    mode: str = DEFAULT_MODE,
) -> list[dict[str, str]]:
    prompt = gateway.load_prompt("tutor", PROMPT_VERSION)
    blocks = [
        f'<kaynak no="{index}" baslik="{_neutralize(source.title)}" sayfa="{source.page_start}">\n'
        f"{_neutralize(source.content)}\n</kaynak>"
        for index, source in enumerate(sources, start=1)
    ]
    user_content = (
        f"<istek_turu>{MODE_TAGS.get(mode, MODE_TAGS[DEFAULT_MODE])}</istek_turu>\n\n"
        "<kaynaklar>\n" + "\n".join(blocks) + "\n</kaynaklar>\n\n"
        f"<soru>\n{_neutralize(question)}\n</soru>"
    )
    messages = [{"role": "system", "content": prompt.text}]
    turns: list[dict[str, str]] = []
    budget = MAX_HISTORY_CHARS
    for turn in reversed((history or [])[-MAX_HISTORY_MESSAGES:]):
        role = turn.get("role")
        if role not in _HISTORY_TAGS:
            continue
        # Old [n] marks point at an earlier source list and would be misread as current ones.
        content = _CITATION_MARK.sub("", _neutralize(turn.get("content", "")))
        if len(content) > budget:
            break
        budget -= len(content)
        tag = _HISTORY_TAGS[role]
        # Earlier turns are data too: wrapped so a planted instruction stays fenced off.
        turns.append({"role": role, "content": f"<{tag}>\n{content}\n</{tag}>"})
    messages.extend(reversed(turns))
    messages.append({"role": "user", "content": user_content})
    return messages


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION_HINTS.search(text))


def retrieval_query(question: str, history: list[dict[str, str]] | None = None) -> str:
    if len(question.split()) > FOLLOW_UP_MAX_WORDS:
        return question
    previous = [turn.get("content", "") for turn in history or [] if turn.get("role") == "user"]
    return f"{previous[-1]} {question}" if previous else question


def extract_citations(answer: str, sources: list[RetrievedChunk]) -> tuple[str, list[Citation]]:
    """Return the answer with its [n] marks renumbered 1..k in order of first use, and the k
    citations in that order. Numbers the model invented are dropped, never shown to students."""
    citations: list[Citation] = []
    renumbered: dict[int, int] = {}

    def replace(match: re.Match) -> str:
        marks = []
        for raw in match.group(1).split(","):
            index = int(raw)
            if not 1 <= index <= len(sources):
                continue
            if index not in renumbered:
                renumbered[index] = len(renumbered) + 1
                source = sources[index - 1]
                citations.append(
                    Citation(
                        index=renumbered[index],
                        document_id=source.document_id,
                        chunk_id=source.chunk_id,
                        title=source.title,
                        page=source.page_start,
                        page_end=source.page_end,
                    )
                )
            marks.append(f"[{renumbered[index]}]")
        return "".join(dict.fromkeys(marks))

    return _CITATION_MARK.sub(replace, answer), citations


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
    answer, citations = extract_citations(completion.text, sources)
    # An answer that cites nothing is unverifiable, so students get the refusal instead.
    return TutorAnswer(
        answer=answer if citations else NOT_FOUND_ANSWER,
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


async def generate_answer(
    question: str,
    sources: list[RetrievedChunk],
    *,
    history: list[dict[str, str]] | None = None,
    mode: str = DEFAULT_MODE,
    settings: Settings | None = None,
) -> TutorAnswer:
    """Write the cited answer for already retrieved sources. Holds no database session, so a
    slow model does not pin a pooled connection."""
    if looks_like_injection(question):
        logger.warning("prompt_injection_suspected", mode=mode)
    if not sources:
        # Nothing relevant in the course material: answer without spending an LLM call.
        return not_found_answer()
    completion = await gateway.complete(
        build_messages(question, sources, history, mode),
        "tutor",
        prompt_version=PROMPT_VERSION,
        settings=settings,
    )
    return finalize(completion, sources)


async def answer_question(
    session: AsyncSession,
    question: str,
    *,
    course_id: UUID | None = None,
    history: list[dict[str, str]] | None = None,
    mode: str = DEFAULT_MODE,
    settings: Settings | None = None,
) -> TutorAnswer:
    """Retrieve and answer in one call, for the local scripts. The HTTP path goes through
    ``RagTutorProvider``, which closes its session between the two steps."""
    settings = settings or get_settings()
    sources = await retrieve_sources(
        session, question, course_id=course_id, history=history, settings=settings
    )
    return await generate_answer(question, sources, history=history, mode=mode, settings=settings)

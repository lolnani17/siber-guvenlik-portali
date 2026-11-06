import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.content.chunking import chunk_pages
from app.content.models import EMBEDDING_DIMENSIONS, Chunk, Document
from app.content.parsing import extract_pdf_pages
from app.core.config import Settings, get_settings
from app.llm import gateway

logger = structlog.get_logger(__name__)

CANDIDATES_PER_RETRIEVER = 20
RRF_K = 60
_QUERY_TERM = re.compile(r"\w{3,}", re.UNICODE)


class IngestError(ValueError):
    pass


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: UUID
    document_id: UUID
    title: str
    page_start: int
    page_end: int
    content: str
    similarity: float  # cosine similarity to the question, also for keyword-only matches
    score: float  # fused RRF score used for ordering


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.7f}" for value in vector) + "]"


async def ingest_pdf(
    session: AsyncSession,
    path: Path,
    *,
    title: str,
    course_id: UUID | None = None,
    settings: Settings | None = None,
) -> Document:
    """Parse → chunk → embed → store. Re-ingesting the same file returns the existing document."""
    settings = settings or get_settings()
    title = title.strip()
    # Students see this as the citation label (SourceReference.title is 1-300 characters).
    if not 1 <= len(title) <= 300:
        raise IngestError("The document title must be 1-300 characters.")
    if settings.embedding_dimensions != EMBEDDING_DIMENSIONS:
        raise IngestError("EMBEDDING_DIMENSIONS does not match the chunks.embedding column.")

    sha256 = _sha256(path)
    existing = await session.scalar(
        select(Document).where(
            Document.sha256 == sha256,
            Document.course_id.is_(None) if course_id is None else Document.course_id == course_id,
            Document.is_active.is_(True),
        )
    )
    if existing is not None:
        logger.info("ingest_skipped_duplicate", document_id=str(existing.id))
        return existing

    pages = extract_pdf_pages(path)
    if not pages:
        raise IngestError("No extractable text; scanned PDFs need OCR first.")
    drafts = chunk_pages(pages)
    vectors = await gateway.embed([draft.content for draft in drafts], settings=settings)

    document = Document(
        course_id=course_id,
        title=title,
        source_type="pdf",
        sha256=sha256,
        page_count=pages[-1].page,
        embedding_model=settings.embedding_model,
    )
    document.chunks = [
        Chunk(
            ordinal=draft.ordinal,
            content=draft.content,
            page_start=draft.page_start,
            page_end=draft.page_end,
            embedding=vector,
        )
        for draft, vector in zip(drafts, vectors, strict=True)
    ]
    session.add(document)
    await session.commit()
    logger.info("ingest_done", document_id=str(document.id), chunks=len(drafts), pages=len(pages))
    return document


def keyword_query(question: str) -> str | None:
    """OR-joined tsquery of plain word terms; user text never reaches tsquery syntax."""
    terms = list(dict.fromkeys(term.lower() for term in _QUERY_TERM.findall(question)))
    return " | ".join(terms[:32]) or None


async def search(
    session: AsyncSession,
    question: str,
    *,
    course_id: UUID | None = None,
    top_k: int | None = None,
    settings: Settings | None = None,
) -> list[RetrievedChunk]:
    """Hybrid retrieval: pgvector cosine + full-text, fused with Reciprocal Rank Fusion.

    The scope is exact and fails closed: a course sees only its own documents, and None means
    course-less documents only (local evaluation), never "every course".
    """
    settings = settings or get_settings()
    top_k = top_k or settings.rag_top_k
    [query_vector] = await gateway.embed([question], settings=settings)

    # Vectors from another embedding model live in a different space: comparing them with
    # this query's vector would rank noise. Re-ingest after changing EMBEDDING_MODEL.
    scope = (
        "d.is_active AND d.embedding_model = :embedding_model"
        " AND d.course_id IS NOT DISTINCT FROM CAST(:course_id AS uuid)"
    )
    params = {
        "course_id": course_id,
        "embedding_model": settings.embedding_model,
        "limit": CANDIDATES_PER_RETRIEVER,
    }
    # With a WHERE on course/model, HNSW may stop after ef_search candidates and return too
    # few rows once several courses exist; iterative scan keeps searching (pgvector >= 0.8).
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    vector_rows = (
        await session.execute(
            text(
                f"""
                SELECT c.id, 1 - (c.embedding <=> CAST(:qvec AS vector)) AS similarity
                FROM chunks c JOIN documents d ON d.id = c.document_id
                WHERE {scope}
                ORDER BY c.embedding <=> CAST(:qvec AS vector)
                LIMIT :limit
                """
            ),
            {**params, "qvec": _vector_literal(query_vector)},
        )
    ).all()

    keyword_rows = []
    tsquery = keyword_query(question)
    if tsquery:
        keyword_rows = (
            await session.execute(
                text(
                    f"""
                    SELECT c.id
                    FROM chunks c JOIN documents d ON d.id = c.document_id
                    WHERE {scope} AND c.tsv @@ to_tsquery('simple', :tsq)
                    ORDER BY ts_rank_cd(c.tsv, to_tsquery('simple', :tsq)) DESC
                    LIMIT :limit
                    """
                ),
                {**params, "tsq": tsquery},
            )
        ).all()

    fused: dict[UUID, float] = {}
    for ranking in ([row.id for row in vector_rows], [row.id for row in keyword_rows]):
        for rank, chunk_id in enumerate(ranking):
            fused[chunk_id] = fused.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank + 1)

    best = sorted(fused, key=fused.__getitem__, reverse=True)[:top_k]
    if not best:
        return []
    # Keyword-only candidates need a real cosine score too, or the similarity gate drops them.
    rows = (
        await session.execute(
            select(
                Chunk,
                Document.title,
                (1 - Chunk.embedding.cosine_distance(query_vector)).label("similarity"),
            )
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.id.in_(best))
        )
    ).all()
    by_id = {chunk.id: (chunk, title) for chunk, title, _ in rows}
    similarity = {chunk.id: float(score) for chunk, _, score in rows}
    return [
        RetrievedChunk(
            chunk_id=chunk_id,
            document_id=by_id[chunk_id][0].document_id,
            title=by_id[chunk_id][1],
            page_start=by_id[chunk_id][0].page_start,
            page_end=by_id[chunk_id][0].page_end,
            content=by_id[chunk_id][0].content,
            similarity=similarity[chunk_id],
            score=fused[chunk_id],
        )
        for chunk_id in best
    ]

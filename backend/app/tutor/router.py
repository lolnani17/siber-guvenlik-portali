import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.db.session import get_db_session
from app.llm.gateway import LLMError
from app.tutor import service
from app.tutor.schemas import AskRequest, TutorAnswer

router = APIRouter(prefix="/tutor", tags=["tutor"])


@router.post("/ask", response_model=TutorAnswer)
async def ask(
    request: AskRequest,
    _user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> TutorAnswer:
    """Stateless RAG answer. Conversation storage and course access checks are B-06's
    `/tutor/conversations` API; this endpoint lets the UI integrate before that lands."""
    try:
        return await service.answer_question(
            session,
            request.question,
            course_id=request.course_id,
            history=[turn.model_dump() for turn in request.history],
        )
    except LLMError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is temporarily unavailable.",
        ) from exc


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/ask/stream")
async def ask_stream(
    request: AskRequest,
    _user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    """Server-sent events: ``delta`` {text}…, then ``done`` (a TutorAnswer) or ``error``.
    Retrieval runs before the response starts, so the DB session is not held while streaming."""
    history = [turn.model_dump() for turn in request.history]
    try:
        sources = await service.retrieve_sources(
            session, request.question, course_id=request.course_id, history=history
        )
    except LLMError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is temporarily unavailable.",
        ) from exc
    finally:
        # yield-dependencies are cleaned up only after the stream ends; return the pooled
        # connection now instead of holding it for a minute-long local-model answer.
        await session.close()

    async def events() -> AsyncIterator[str]:
        try:
            async for event in service.stream_answer(request.question, sources, history=history):
                yield _sse(event["event"], event["data"])
        except LLMError:
            yield _sse("error", {"detail": "AI service is temporarily unavailable."})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # no-transform keeps compressing proxies (e.g. `next start`) from buffering the events.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )

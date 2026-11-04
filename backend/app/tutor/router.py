from fastapi import APIRouter, Depends, HTTPException, status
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
        return await service.answer_question(session, request.question, course_id=request.course_id)
    except LLMError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI service is temporarily unavailable.",
        ) from exc

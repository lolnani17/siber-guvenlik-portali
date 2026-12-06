from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.tutor_api import service
from app.tutor_api.dev_mock_provider import DevelopmentMockTutorProvider
from app.tutor_api.events import get_tutor_event_sink
from app.tutor_api.ports import TutorProvider, TutorProviderUnavailable
from app.tutor_api.schemas import (
    ConversationCreate, ConversationList, ConversationMessages, ConversationRead, FeedbackUpdate,
    MessageCreate, MessagePendingResponse, MessageRead, MessageSendResponse, ProblemDetails,
)
from app.users.service import get_or_create_user

router = APIRouter(prefix="/tutor", tags=["tutor"])


def _student(identity: CurrentUser) -> None:
    if "student" not in identity.roles:
        raise HTTPException(status_code=403, detail="Student role required.")


async def _user_id(session: AsyncSession, identity: CurrentUser) -> UUID:
    return (await get_or_create_user(session, identity)).id


def get_tutor_provider(request: Request, settings: Settings = Depends(get_settings)) -> TutorProvider:
    configured = getattr(request.app.state, "tutor_provider", None)
    if configured is not None:
        return configured
    if settings.tutor_provider_mode == "mock" and settings.app_env.lower() in {"local", "development", "test"}:
        return DevelopmentMockTutorProvider()
    return _UnavailableProvider()


class _UnavailableProvider:
    async def generate(self, request):
        raise TutorProviderUnavailable


def _not_found(exc: Exception) -> None:
    if isinstance(exc, service.TutorNotFound):
        raise HTTPException(status_code=404, detail="Tutor resource not found.") from exc


def _message(row) -> MessageRead:
    return MessageRead.model_validate(row)


def _problem_response(description: str, *, retry_after: str | None = None) -> dict:
    response = {
        "description": description,
        "content": {
            "application/problem+json": {
                "schema": ProblemDetails.model_json_schema(),
            }
        },
    }
    if retry_after is not None:
        response["headers"] = {
            "Retry-After": {
                "description": retry_after,
                "schema": {"type": "integer", "minimum": 1},
            }
        }
    return response


@router.post("/conversations", response_model=ConversationRead, status_code=201)
async def create_conversation(payload: ConversationCreate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings)) -> ConversationRead:
    _student(identity)
    user_id = await _user_id(session, identity)
    try:
        row = await service.create_conversation(session, user_id=user_id,
                                                course_id=payload.course_id, title=payload.title,
                                                per_day=settings.tutor_conversations_per_day)
    except service.TutorNotFound as exc:
        _not_found(exc)
    except service.TutorRateLimit as exc:
        raise HTTPException(status_code=429, detail="Too many new conversations today.",
                            headers={"Retry-After": str(exc.retry_after)}) from exc
    return ConversationRead.model_validate(row)


@router.get("/conversations", response_model=ConversationList)
async def get_conversations(course_id: UUID | None = None, limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=1_000_000), identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session), settings: Settings = Depends(get_settings)) -> ConversationList:
    _student(identity)
    if limit > settings.tutor_page_limit:
        raise HTTPException(status_code=422, detail="Limit exceeds configured maximum.")
    rows, total = await service.list_conversations(session, user_id=await _user_id(session, identity),
        limit=limit, offset=offset, course_id=course_id)
    return ConversationList(items=[ConversationRead.model_validate(x) for x in rows],
                            total=total, limit=limit, offset=offset)


@router.get("/conversations/{conversation_id}", response_model=ConversationRead)
async def get_conversation(conversation_id: UUID, identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session)) -> ConversationRead:
    _student(identity)
    try:
        row = await service.get_conversation(session, user_id=await _user_id(session, identity),
                                             conversation_id=conversation_id)
    except service.TutorNotFound as exc:
        _not_found(exc)
    return ConversationRead.model_validate(row)


@router.get("/conversations/{conversation_id}/messages", response_model=ConversationMessages)
async def get_messages(conversation_id: UUID, limit: int = Query(50, ge=1, le=100),
    before_id: UUID | None = None, identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session), settings: Settings = Depends(get_settings)) -> ConversationMessages:
    _student(identity)
    if limit > settings.tutor_message_page_limit:
        raise HTTPException(status_code=422, detail="Limit exceeds configured maximum.")
    try:
        conversation = await service.get_conversation(session, user_id=await _user_id(session, identity),
                                                      conversation_id=conversation_id)
        rows, cursor = await service.list_messages(session, conversation=conversation,
                                                   limit=limit, before_id=before_id)
    except service.TutorNotFound as exc:
        _not_found(exc)
    return ConversationMessages(conversation_id=conversation_id, items=[_message(x) for x in rows],
                                limit=limit, next_before_id=cursor)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageSendResponse | MessagePendingResponse,
    responses={
        200: {
            "model": MessageSendResponse,
            "description": "A previously completed or terminal result was replayed.",
        },
        201: {
            "model": MessageSendResponse,
            "description": "The provider result was persisted, including a successful retry.",
        },
        202: {
            "model": MessagePendingResponse,
            "description": "An identical request is still pending; poll the returned URL.",
            "headers": {
                "Retry-After": {
                    "description": "Seconds to wait before polling the pending request.",
                    "schema": {"type": "integer", "minimum": 1},
                }
            },
        },
        401: _problem_response("Missing or invalid access token."),
        403: _problem_response("The caller lacks the student role."),
        404: _problem_response("Conversation is missing or inaccessible."),
        409: _problem_response("The request ID was reused with different content."),
        422: _problem_response("The request does not match the Tutor API contract."),
        429: _problem_response(
            "The caller's Tutor quota was exceeded.",
            retry_after="Seconds until the caller may retry.",
        ),
        502: _problem_response("The provider returned an invalid result."),
        503: _problem_response(
            "The provider is unavailable or rate limited. Retry-After is present for upstream rate limits.",
            retry_after="Seconds until an upstream rate-limited request may be retried.",
        ),
        504: _problem_response("The provider timed out; the request is not automatically redispatched."),
    },
)
async def send_message(conversation_id: UUID, payload: MessageCreate, response: Response,
    identity: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_db_session),
    provider: TutorProvider = Depends(get_tutor_provider), settings: Settings = Depends(get_settings)):
    _student(identity)
    try:
        user_msg, assistant, replayed, pending = await service.send_message(
            session, user_id=await _user_id(session, identity), conversation_id=conversation_id,
            payload=payload, provider=provider, max_content_chars=settings.tutor_max_content_chars,
            history_limit=settings.tutor_history_messages, rate_per_minute=settings.tutor_rate_per_minute,
            rate_per_day=settings.tutor_rate_per_day, timeout_seconds=settings.tutor_provider_timeout_seconds,
            pending_lease_seconds=settings.tutor_pending_lease_seconds,
            max_context_chars=settings.tutor_max_context_chars,
            max_retries=settings.tutor_max_retries)
    except service.TutorNotFound as exc:
        _not_found(exc)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Message exceeds configured length.") from exc
    except service.TutorConflict as exc:
        raise HTTPException(status_code=409, detail="client_request_id already used with different content.") from exc
    except service.TutorRateLimit as exc:
        raise HTTPException(status_code=429, detail="Tutor request quota exceeded.",
                            headers={"Retry-After": str(exc.retry_after)}) from exc
    except service.TutorUnavailable as exc:
        raise HTTPException(status_code=503, detail="Tutor provider unavailable.") from exc
    except service.TutorUpstreamRateLimit as exc:
        retry = max(1, min(exc.retry_after, 3600))
        raise HTTPException(status_code=503, detail="Tutor provider is rate limited.",
                            headers={"Retry-After": str(retry)}) from exc
    except service.TutorTimeout as exc:
        raise HTTPException(status_code=504, detail="Tutor provider timed out.") from exc
    except service.TutorProviderFailure as exc:
        raise HTTPException(status_code=502, detail="Tutor provider returned an invalid result.") from exc
    sink = get_tutor_event_sink()
    await sink.record("generation_completed", {
        "mode": payload.mode.value,
        "status": "pending" if pending else ("replayed" if replayed else "completed"),
        "is_mock": bool(getattr(assistant, "is_mock", False)),
        "source_found": bool(getattr(assistant, "source_found", False)),
    })
    if pending:
        response.status_code = 202
        response.headers["Retry-After"] = "1"
        return MessagePendingResponse(conversation_id=conversation_id, request_id=payload.client_request_id,
            user_message_id=user_msg.id, assistant_message_id=assistant.id,
            poll_url=f"/api/v1/tutor/conversations/{conversation_id}/messages")
    response.status_code = 200 if replayed else 201
    return MessageSendResponse(conversation_id=conversation_id, request_id=payload.client_request_id,
                               user_message=MessageRead.model_validate(user_msg),
                               assistant_message=MessageRead.model_validate(assistant))


@router.put("/messages/{message_id}/feedback", response_model=MessageRead)
async def set_feedback(message_id: UUID, payload: FeedbackUpdate,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session)) -> MessageRead:
    """The student rates one of their own completed answers (quality data, architecture §6.2)."""
    _student(identity)
    user_id = await _user_id(session, identity)
    try:
        message = await service.set_feedback(session, user_id=user_id, message_id=message_id,
                                             rating=payload.rating)
    except service.TutorNotFound as exc:
        _not_found(exc)
    return MessageRead.model_validate(message)

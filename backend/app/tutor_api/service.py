"""Conversation orchestration. Provider I/O always occurs outside DB transactions."""

import asyncio
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, text, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.courses.models import Course, Enrollment
from app.tutor_api.models import TutorConversation, TutorMessage
from app.tutor_api.ports import (
    ContextMessage,
    TutorGenerationRequest,
    TutorGenerationResult,
    TutorProvider,
    TutorProviderError,
    TutorProviderRateLimited,
    TutorProviderTimeout,
    TutorProviderUnavailable,
    VerifiedCourseContext,
)
from app.tutor_api.schemas import MessageCreate


class TutorNotFound(Exception):
    pass


class TutorConflict(Exception):
    pass


class TutorRateLimit(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after


class TutorUnavailable(Exception):
    pass


class TutorProviderFailure(Exception):
    pass


class TutorTimeout(Exception):
    pass


class TutorUpstreamRateLimit(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after


async def _assert_course_access(session: AsyncSession, course_id: UUID, user_id: UUID) -> Course:
    course = (
        await session.execute(
            select(Course)
            .join(Enrollment, Enrollment.course_id == Course.id)
            .where(Course.id == course_id,
                   Enrollment.user_id == user_id)
        )
    ).scalar_one_or_none()
    if course is None:
        raise TutorNotFound
    return course


async def create_conversation(session: AsyncSession, *, user_id: UUID, course_id: UUID, title: str | None):
    await _assert_course_access(session, course_id, user_id)
    conversation = TutorConversation(user_id=user_id, course_id=course_id, title=title)
    session.add(conversation)
    await session.commit()
    await session.refresh(conversation)
    return conversation


async def list_conversations(session: AsyncSession, *, user_id: UUID, limit: int, offset: int,
                             course_id: UUID | None = None):
    # Membership is re-evaluated at request time; unenrolled courses disappear.
    accessible = select(Enrollment.course_id).where(Enrollment.user_id == user_id)
    base = select(TutorConversation).where(
        TutorConversation.user_id == user_id, TutorConversation.course_id.in_(accessible)
    )
    if course_id is not None:
        base = base.where(TutorConversation.course_id == course_id)
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = (await session.execute(base.order_by(TutorConversation.updated_at.desc(), TutorConversation.id)
                                  .limit(limit).offset(offset))).scalars().all()
    return rows, int(total or 0)


async def get_conversation(session: AsyncSession, *, user_id: UUID, conversation_id: UUID):
    conversation = (await session.execute(select(TutorConversation).where(
        TutorConversation.id == conversation_id, TutorConversation.user_id == user_id
    ))).scalar_one_or_none()
    if conversation is None:
        raise TutorNotFound
    await _assert_course_access(session, conversation.course_id, user_id)
    return conversation



async def get_completed_answer(session: AsyncSession, *, user_id: UUID, message_id: UUID):
    """A completed assistant message the caller may read (same owner and course checks as
    get_conversation); anything else is TutorNotFound so foreign IDs reveal nothing."""
    message = (await session.execute(select(TutorMessage).where(
        TutorMessage.id == message_id, TutorMessage.role == "assistant",
        TutorMessage.status == "completed",
    ))).scalar_one_or_none()
    if message is None or not message.content:
        raise TutorNotFound
    await get_conversation(session, user_id=user_id, conversation_id=message.conversation_id)
    return message


async def set_feedback(session: AsyncSession, *, user_id: UUID, message_id: UUID,
                       rating: int | None):
    """Record the caller's rating of one of their own completed answers."""
    message = await get_completed_answer(session, user_id=user_id, message_id=message_id)
    message.feedback = rating
    message.feedback_at = datetime.now(UTC) if rating is not None else None
    await session.commit()
    return message

async def list_messages(session: AsyncSession, *, conversation: TutorConversation,
                        limit: int, before_id: UUID | None):
    statement = select(TutorMessage).where(TutorMessage.conversation_id == conversation.id)
    if before_id is not None:
        before = (await session.execute(select(TutorMessage.created_at, TutorMessage.id).where(
            TutorMessage.id == before_id, TutorMessage.conversation_id == conversation.id
        ))).one_or_none()
        if before is None:
            raise TutorNotFound
        statement = statement.where(
            tuple_(TutorMessage.created_at, TutorMessage.id) < tuple_(before.created_at, before.id)
        )
    rows = (await session.execute(statement.order_by(TutorMessage.created_at.desc(), TutorMessage.id)
                                  .limit(limit + 1))).scalars().all()
    has_more = len(rows) > limit
    rows = list(reversed(rows[:limit]))
    return rows, rows[0].id if has_more and rows else None


async def _check_quota(session: AsyncSession, *, user_id: UUID, per_minute: int, per_day: int):
    # Transaction-scoped lock serializes quota checks and inserts per user.
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                          {"key": str(user_id)})
    now = datetime.now(UTC)
    counts = (await session.execute(
        select(
            func.count().filter(TutorMessage.created_at >= now - timedelta(minutes=1)).label("minute"),
            func.count().filter(TutorMessage.created_at >= now - timedelta(days=1)).label("day"),
        ).join(TutorConversation, TutorConversation.id == TutorMessage.conversation_id)
        .where(TutorConversation.user_id == user_id, TutorMessage.role == "user")
    )).one()
    if counts.minute >= per_minute or counts.day >= per_day:
        recent = (await session.execute(select(func.min(TutorMessage.created_at)).join(
            TutorConversation, TutorConversation.id == TutorMessage.conversation_id
        ).where(TutorConversation.user_id == user_id, TutorMessage.role == "user",
                TutorMessage.created_at >= now - (timedelta(minutes=1) if counts.minute >= per_minute else timedelta(days=1))))).scalar_one_or_none()
        window = timedelta(minutes=1) if counts.minute >= per_minute else timedelta(days=1)
        retry = max(1, int(((recent or now) + window - now).total_seconds()))
        raise TutorRateLimit(retry)


async def send_message(
    session: AsyncSession, *, user_id: UUID, conversation_id: UUID, payload: MessageCreate,
    provider: TutorProvider, max_content_chars: int, history_limit: int, rate_per_minute: int,
    rate_per_day: int, timeout_seconds: float, pending_lease_seconds: int,
    max_context_chars: int,
):
    """Return (user row, assistant row, replayed, pending)."""
    if len(payload.content) > max_content_chars:
        raise ValueError("content_too_long")
    if len(payload.content) > max_context_chars:
        raise ValueError("message_exceeds_context_budget")

    # All claims are serialized on the conversation row. Transaction ends before provider call.
    conversation = (await session.execute(select(TutorConversation).where(
        TutorConversation.id == conversation_id, TutorConversation.user_id == user_id
    ).with_for_update())).scalar_one_or_none()
    if conversation is None:
        raise TutorNotFound
    course = await _assert_course_access(session, conversation.course_id, user_id)

    existing = (await session.execute(select(TutorMessage).where(
        TutorMessage.client_request_id == payload.client_request_id
    ))).scalar_one_or_none()
    if existing is not None:
        if existing.conversation_id != conversation_id or existing.content != payload.content or existing.mode != payload.mode.value:
            raise TutorConflict
        assistant = (await session.execute(select(TutorMessage).where(
            TutorMessage.conversation_id == conversation_id,
            TutorMessage.turn_index == existing.turn_index, TutorMessage.role == "assistant"
        ))).scalar_one()
        if assistant.status == "pending" and assistant.generation_expires_at and assistant.generation_expires_at <= datetime.now(UTC):
            assistant.status, assistant.error_code = "failed", "generation_outcome_unknown"
            assistant.retryable = False
            await session.commit()
            return existing, assistant, True, False
        if assistant.status == "failed" and assistant.retryable and assistant.attempt_count < 2:
            assistant.status, assistant.error_code, assistant.retryable = "pending", None, False
            assistant.attempt_count += 1
            assistant.generation_expires_at = datetime.now(UTC) + timedelta(seconds=pending_lease_seconds)
            await session.commit()
            user_message = existing
            prior = (await session.execute(select(TutorMessage).where(
                TutorMessage.conversation_id == conversation_id, TutorMessage.status == "completed",
                TutorMessage.turn_index < existing.turn_index
            ).order_by(TutorMessage.turn_index.desc(), TutorMessage.role).limit(history_limit))).scalars().all()
        else:
            return existing, assistant, assistant.status != "pending", assistant.status == "pending"
    else:
        await _check_quota(session, user_id=user_id, per_minute=rate_per_minute, per_day=rate_per_day)
        prior = (await session.execute(select(TutorMessage).where(
            TutorMessage.conversation_id == conversation_id, TutorMessage.status == "completed"
        ).order_by(TutorMessage.turn_index.desc(), TutorMessage.role).limit(history_limit))).scalars().all()
        turn = conversation.next_turn_index
        user_message = TutorMessage(conversation_id=conversation_id, turn_index=turn, role="user",
            mode=payload.mode.value, content=payload.content, status="completed",
            client_request_id=payload.client_request_id, source_found=None, citations=[])
        assistant = TutorMessage(conversation_id=conversation_id, turn_index=turn, role="assistant",
            mode=payload.mode.value, content=None, status="pending", client_request_id=None,
            source_found=None, citations=[], generation_expires_at=datetime.now(UTC)+timedelta(seconds=pending_lease_seconds))
        session.add_all([user_message, assistant])
        conversation.next_turn_index += 1
        conversation.last_message_at = datetime.now(UTC)
        try:
            await session.commit()
        except IntegrityError as exc:
            await session.rollback()
            winner = (await session.execute(select(TutorMessage).where(
                TutorMessage.client_request_id == payload.client_request_id
            ))).scalar_one_or_none()
            if winner is None:
                raise
            if winner.conversation_id != conversation_id or winner.content != payload.content or winner.mode != payload.mode.value:
                raise TutorConflict from exc
            winner_assistant = (await session.execute(select(TutorMessage).where(
                TutorMessage.conversation_id == conversation_id,
                TutorMessage.turn_index == winner.turn_index, TutorMessage.role == "assistant"
            ))).scalar_one()
            return winner, winner_assistant, winner_assistant.status != "pending", winner_assistant.status == "pending"
        await session.refresh(user_message)
        await session.refresh(assistant)

    bounded_history: list[ContextMessage] = []
    remaining_chars = max(0, max_context_chars - len(payload.content))
    for message in reversed(prior):
        content = message.content or ""
        if len(content) <= remaining_chars:
            bounded_history.append(ContextMessage(role=message.role, content=content))
            remaining_chars -= len(content)
        if remaining_chars == 0:
            break
    bounded_history.reverse()

    request = TutorGenerationRequest(
        conversation_id=conversation.id, client_request_id=payload.client_request_id,
        course=VerifiedCourseContext(course_id=course.id, code=course.code,
                                     term=course.term, title=course.title),
        mode=payload.mode, message=payload.content,
        history=tuple(bounded_history),
        context_budget_chars=max_context_chars,
    )
    started = time.monotonic()
    try:
        async with asyncio.timeout(timeout_seconds):
            result: TutorGenerationResult = await provider.generate(request)
        if not result.answer.strip() or result.source_found != bool(result.citations):
            raise TutorProviderError("invalid_result")
        assistant.content = result.answer
        assistant.source_found = result.source_found
        assistant.citations = [ref.model_dump(mode="json") for ref in result.citations]
        assistant.is_mock = result.is_mock
        assistant.tokens_in, assistant.tokens_out = result.tokens_in, result.tokens_out
        assistant.status, assistant.error_code = "completed", None
    except TimeoutError as exc:
        assistant.status, assistant.error_code, assistant.retryable = "failed", "provider_timeout", False
        raise TutorTimeout from exc
    except TutorProviderTimeout as exc:
        assistant.status, assistant.error_code, assistant.retryable = "failed", "provider_timeout", False
        raise TutorTimeout from exc
    except TutorProviderRateLimited as exc:
        assistant.status, assistant.error_code, assistant.retryable = "failed", "provider_rate_limited", True
        await session.commit()
        raise TutorUpstreamRateLimit(exc.retry_after) from exc
    except TutorProviderUnavailable as exc:
        assistant.status, assistant.error_code, assistant.retryable = "failed", "provider_unavailable", True
        await session.commit()
        raise TutorUnavailable from exc
    except TutorProviderError as exc:
        assistant.status, assistant.error_code, assistant.retryable = "failed", "provider_error", False
        await session.commit()
        raise TutorProviderFailure from exc
    except Exception as exc:
        assistant.status, assistant.error_code, assistant.retryable = "failed", "provider_error", False
        await session.commit()
        raise TutorProviderFailure from exc
    finally:
        assistant.latency_ms = max(0, int((time.monotonic() - started) * 1000))
        if assistant.status != "pending":
            assistant.generation_expires_at = None
            await session.commit()
    await session.refresh(assistant)
    return user_message, assistant, False, False

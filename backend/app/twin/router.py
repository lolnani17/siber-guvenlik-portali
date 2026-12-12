"""Avatar endpoints for students: one of their own completed tutor answers as a talking video.

The answer is read from tutor_api's stored, completed assistant messages (as the voice module
does); this module never writes tutor tables and never lets a client choose whose answer to show.
"""

from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.tutor_api import service as tutor_service
from app.twin.ports import TalkingHead, TwinUnavailable
from app.users.service import get_or_create_user
from app.voice.clone import ClonedVoiceTTS
from app.voice.media_access import can_use_media
from app.voice.limits import VoiceRateLimiter
from app.voice.ports import TextToSpeech, VoiceUnavailable
from app.voice.text import sentences, speakable

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/twin", tags=["twin"])
_limiter = VoiceRateLimiter()
# A video of a student's own answer is their private data; no cache may keep it.
_PRIVATE = {"Cache-Control": "no-store"}


def _student(identity: CurrentUser) -> None:
    if "student" not in identity.roles:
        raise HTTPException(status_code=403, detail="Student role required.")


def _throttle(identity: CurrentUser, settings: Settings) -> None:
    wait = _limiter.retry_after(identity.sub, settings.twin_requests_per_minute)
    if wait is not None:
        raise HTTPException(
            status_code=429, detail="Too many avatar requests.", headers={"Retry-After": str(wait)}
        )


def _parts(request: Request) -> tuple[TalkingHead, TextToSpeech]:
    # Looked up after the role check: a disabled feature must not answer 503 to a caller who
    # should get 403 (same order as the voice routes).
    head = getattr(request.app.state, "talking_head", None)
    tts = getattr(request.app.state, "text_to_speech", None)
    if head is None or tts is None:
        raise HTTPException(status_code=503, detail="The avatar is not configured.")
    return head, tts


def _check_media(head: TalkingHead, tts: TextToSpeech) -> None:
    head.check_current_consent()
    if isinstance(tts, ClonedVoiceTTS):
        if tts.media_identity != head.media_identity:
            raise TwinUnavailable("The voice and avatar have different authorized identities.")
        tts.check_current_consent()


def _clip(text: str, max_chars: int) -> tuple[str, bool]:
    """Whole sentences up to max_chars: render time grows with the length of the speech."""
    if len(text) <= max_chars:
        return text, False
    kept: list[str] = []
    for sentence in sentences(text, max_chars=max_chars):
        if len(" ".join([*kept, sentence])) > max_chars:
            break
        kept.append(sentence)
    return " ".join(kept) or text[:max_chars], True


@router.get("/config")
async def config(
    request: Request, response: Response, course_id: UUID | None = None,
    identity: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_db_session),
) -> dict[str, bool | str | None]:
    """Whether the UI may offer the avatar, and the labels it must show next to it."""
    _student(identity)
    response.headers.update(_PRIVATE)
    head = getattr(request.app.state, "talking_head", None)
    tts = getattr(request.app.state, "text_to_speech", None)
    available = False
    if head is not None and tts is not None:
        try:
            _check_media(head, tts)
            available = await can_use_media(
                session, head.media_identity, course_id=course_id, student_sub=identity.sub
            )
        except (VoiceUnavailable, TwinUnavailable):
            pass
    return {
        "video_output": available,
        "video_label": head.video_label if available else None,
        "voice_label": tts.voice_label if available else None,
    }


@router.get("/messages/{message_id}/video")
async def video(
    message_id: UUID,
    request: Request,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Render one of the caller's completed answers as the professor's talking avatar (MP4 with
    the spoken answer). Long answers are cut at a sentence end; X-Twin-Truncated says so."""
    _student(identity)
    _throttle(identity, settings)
    head, tts = _parts(request)
    user = await get_or_create_user(session, identity)
    try:
        message = await tutor_service.get_completed_answer(
            session, user_id=user.id, message_id=message_id,
            required_course_id=head.media_identity.course_id,
        )
    except tutor_service.TutorNotFound as exc:
        raise HTTPException(status_code=404, detail="Answer not found.") from exc
    media = head.media_identity
    if not await can_use_media(session, media, course_id=media.course_id, student_sub=identity.sub):
        raise HTTPException(status_code=404, detail="Answer not found.")
    text, truncated = _clip(speakable(message.content), settings.twin_max_chars)
    await session.commit()  # release the connection before the slow synthesis and render
    try:
        _check_media(head, tts)
        speech = await tts.synthesize(text)
        clip = await head.render(speech)
    except (VoiceUnavailable, TwinUnavailable) as exc:
        # Worker errors may contain input text or private asset paths.
        logger.warning("twin_render_failed", error_type=type(exc).__name__)
        raise HTTPException(status_code=503, detail="The avatar is unavailable.") from exc
    return Response(
        content=clip.data,
        media_type=clip.media_type,
        headers={**_PRIVATE, "X-Twin-Truncated": "true" if truncated else "false"},
    )

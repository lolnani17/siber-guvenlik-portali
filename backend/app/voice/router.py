"""Voice endpoints for students: speech -> text for questions, text -> speech for answers.

Answers are read from tutor_api's stored, completed assistant messages; this module never
writes tutor tables and never lets a client choose whose message to read.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import current_user
from app.auth.schemas import CurrentUser
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.tutor_api import service as tutor_service
from app.users.service import get_or_create_user
from app.voice.clone import ClonedVoiceTTS
from app.voice.media_access import can_use_media
from app.voice.limits import VoiceRateLimiter
from app.voice.ports import AudioRejected, SpeechToText, TextToSpeech, VoiceUnavailable
from app.voice.text import speakable

router = APIRouter(prefix="/voice", tags=["voice"])
_limiter = VoiceRateLimiter()
# Transcripts and generated speech are a student's private data; no cache may keep them.
_PRIVATE = {"Cache-Control": "no-store"}


def _student(identity: CurrentUser) -> None:
    if "student" not in identity.roles:
        raise HTTPException(status_code=403, detail="Student role required.")


def _throttle(identity: CurrentUser, settings: Settings) -> None:
    wait = _limiter.retry_after(identity.sub, settings.voice_requests_per_minute)
    if wait is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many voice requests.",
            headers={"Retry-After": str(wait)},
        )


# Providers are looked up inside each route, after the role check: a disabled feature must not
# answer 503 to a caller who should get 403 (voice contract draft §2).
def get_stt(request: Request) -> SpeechToText:
    stt = getattr(request.app.state, "speech_to_text", None)
    if stt is None:
        raise HTTPException(status_code=503, detail="Speech input is not configured.")
    return stt


def get_tts(request: Request) -> TextToSpeech:
    tts = getattr(request.app.state, "text_to_speech", None)
    if tts is None:
        raise HTTPException(status_code=503, detail="Speech output is not configured.")
    return tts


@router.get("/config")
async def config(
    request: Request, response: Response, course_id: UUID | None = None,
    identity: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_db_session),
) -> dict[str, bool | str | None]:
    """What the UI may offer: microphone input, spoken answers, and whose voice it is."""
    _student(identity)
    response.headers.update(_PRIVATE)
    tts = getattr(request.app.state, "text_to_speech", None)
    if isinstance(tts, ClonedVoiceTTS):
        try:
            tts.check_current_consent()
            if not await can_use_media(session, tts.media_identity, course_id=course_id, student_sub=identity.sub):
                tts = None
        except VoiceUnavailable:
            tts = None
    return {
        "speech_input": getattr(request.app.state, "speech_to_text", None) is not None,
        "speech_output": tts is not None,
        "voice_label": tts.voice_label if tts is not None else None,
    }


@router.post("/transcribe")
async def transcribe(
    request: Request,
    response: Response,
    identity: CurrentUser = Depends(current_user),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Turn a short recorded question (raw audio body, e.g. audio/webm) into text the student
    can check before sending. Raw bytes keep this free of a multipart parser dependency."""
    _student(identity)
    _throttle(identity, settings)
    stt = get_stt(request)
    content_type = request.headers.get("content-type", "")
    if not content_type.startswith("audio/"):
        raise HTTPException(status_code=415, detail="Send the recording as an audio/* body.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > settings.voice_max_upload_bytes:
            raise HTTPException(status_code=413, detail="Recording is too large.")
    try:
        text = await stt.transcribe(bytes(data), content_type)
    except AudioRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except VoiceUnavailable as exc:
        raise HTTPException(status_code=503, detail="Speech input is unavailable.") from exc
    response.headers.update(_PRIVATE)
    return {"text": text}


@router.get("/messages/{message_id}/speech")
async def speech(
    message_id: UUID,
    request: Request,
    identity: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Read one of the caller's completed tutor answers aloud (citations and markdown out)."""
    _student(identity)
    _throttle(identity, settings)
    tts = get_tts(request)
    media = tts.media_identity if isinstance(tts, ClonedVoiceTTS) else None
    user = await get_or_create_user(session, identity)
    try:
        message = await tutor_service.get_completed_answer(
            session, user_id=user.id, message_id=message_id,
            required_course_id=media.course_id if media else None,
        )
    except tutor_service.TutorNotFound as exc:
        raise HTTPException(status_code=404, detail="Answer not found.") from exc
    if media and not await can_use_media(
        session, media, course_id=media.course_id, student_sub=identity.sub
    ):
        raise HTTPException(status_code=404, detail="Answer not found.")
    text = speakable(message.content)
    await session.commit()  # release the connection before the slow synthesis
    try:
        audio = await tts.synthesize(text)
    except VoiceUnavailable as exc:
        raise HTTPException(status_code=503, detail="Speech output is unavailable.") from exc
    return Response(
        content=audio.data,
        media_type=audio.media_type,
        headers=_PRIVATE,
    )

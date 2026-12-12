"""The professor's likeness is rendered only under written, unwithdrawn consent.

Image and video of a person are biometric personal data (KVKK); architecture §10.1 makes written,
withdrawable consent a precondition. The same consent record as the cloned voice is used
(app/voice/consent.py), with its own scope: consent to the voice is not consent to the face.
"""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from app.twin.ports import TalkingHeadEngine, TwinUnavailable, TwinVideo
from app.voice.consent import ConsentMissing, VoiceConsent, require_consent
from app.voice.ports import SpeechAudio

TWIN_VIDEO = "twin_video"


def video_label(speaker: str) -> str:
    # Architecture §10.1: visible on every answer, never mistaken for a recording of the professor.
    return (
        f"{speaker} görüntüsünün yapay zekâyla üretilmiş kopyası. "
        f"Bu cevap yapay zekâ tarafından üretilmiştir ve {speaker} tarafından onaylanmamıştır."
    )


def check_consent(consent_file: Path, today: date | None = None) -> VoiceConsent:
    try:
        return require_consent(consent_file, TWIN_VIDEO, today or date.today())
    except ConsentMissing as exc:
        raise TwinUnavailable(str(exc)) from exc


class ConsentedTalkingHead:
    def __init__(
        self,
        engine: TalkingHeadEngine,
        consent_file: Path,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._engine = engine
        self._consent_file = consent_file
        self._today = today
        # Fails closed at start-up: without valid consent the avatar is not offered at all.
        consent = self._require()
        self.media_identity = consent.media_identity
        self.video_label = video_label(consent.speaker)

    def _require(self) -> VoiceConsent:
        return check_consent(self._consent_file, self._today())

    def check_current_consent(self) -> None:
        if self._require().media_identity != self.media_identity:
            raise TwinUnavailable("The approved video identity changed; reload authorized assets.")

    async def render(self, speech: SpeechAudio) -> TwinVideo:
        # Checked on every video, so a withdrawal written to the record stops it at once.
        self.check_current_consent()
        return await self._engine.render(speech)

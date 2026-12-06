"""The professor's cloned voice behind the TextToSpeech port.

Choosing an engine is a cost, licence and KVKK decision. Developer A chose XTTS-v2 on
2026-12-06 (local GPU, Turkish, non-commercial licence): app/voice/xtts.py. Another engine only
has to implement VoiceCloneEngine and be registered in ENGINES; consent, labelling and the
routes stay as they are. An unknown engine name keeps the cloned voice off.
"""

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Protocol

from app.voice.consent import TUTOR_ANSWERS, require_consent
from app.voice.ports import SpeechAudio, VoiceUnavailable


class VoiceCloneEngine(Protocol):
    """Speaks text in the voice learned from the professor's prepared recordings."""

    async def synthesize(self, text: str) -> SpeechAudio: ...


def _xtts(options: dict[str, str | None]) -> VoiceCloneEngine:
    # Imported on use, so the default install never loads the engine module.
    from app.voice.xtts import build_xtts

    return build_xtts(options)


# name -> factory(settings_dict).
ENGINES: dict[str, Callable[[dict[str, str | None]], VoiceCloneEngine]] = {"xtts": _xtts}


def voice_label(speaker: str) -> str:
    # Students must never mistake generated speech for a recording (architecture §10.1).
    return f"{speaker} sesinin yapay zekâyla üretilmiş kopyası"


class ClonedVoiceTTS:
    def __init__(
        self,
        engine: VoiceCloneEngine,
        consent_file: Path,
        today: Callable[[], date] = date.today,
    ) -> None:
        self._engine = engine
        self._consent_file = consent_file
        self._today = today
        # Fails closed at start-up: without valid consent the voice is not offered at all.
        consent = require_consent(consent_file, TUTOR_ANSWERS, today())
        self.voice_label = voice_label(consent.speaker)

    async def synthesize(self, text: str) -> SpeechAudio:
        # Checked on every answer, so a withdrawal written to the record stops it at once.
        require_consent(self._consent_file, TUTOR_ANSWERS, self._today())
        return await self._engine.synthesize(text)


def build_cloned_voice(
    engine_name: str | None, consent_file: str | None, options: dict[str, str | None]
) -> ClonedVoiceTTS:
    if not consent_file:
        raise VoiceUnavailable("VOICE_CLONE_CONSENT_FILE is not set.")
    if not engine_name or engine_name not in ENGINES:
        raise VoiceUnavailable(
            f"No voice clone engine {engine_name!r} is available; choose and register one."
        )
    return ClonedVoiceTTS(ENGINES[engine_name](options), Path(consent_file))

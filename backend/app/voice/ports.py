"""Speech in and out for the digital twin (architecture §10, stage 3a).

Providers are swappable: today a local Whisper model and a generic Turkish voice; after the
professor's written consent, a cloned voice (e.g. ElevenLabs or XTTS) implements the same
TextToSpeech port. Routes, auth and the rest of the app do not change.
"""

from dataclasses import dataclass
from typing import Protocol


class VoiceUnavailable(Exception):
    """No provider configured, or the provider failed; the client may retry later."""


class AudioRejected(ValueError):
    """The upload is not usable audio (empty, undecodable, too long)."""


@dataclass(frozen=True)
class SpeechAudio:
    data: bytes
    media_type: str  # e.g. "audio/wav"


class SpeechToText(Protocol):
    async def transcribe(self, audio: bytes, content_type: str) -> str: ...


class TextToSpeech(Protocol):
    #: Shown to students next to the play button; must say whose voice it is.
    voice_label: str

    async def synthesize(self, text: str) -> SpeechAudio: ...

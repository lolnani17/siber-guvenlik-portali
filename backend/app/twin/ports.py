"""The talking avatar of the digital twin (architecture §10, stage 3b).

An engine turns the spoken answer (audio from the voice module's TextToSpeech) and a prepared
portrait of the professor into a short video. Engines are swappable behind TalkingHeadEngine:
today SadTalker on a local GPU, later MuseTalk or a streaming service. Consent, labelling, the
routes and the rest of the app do not change with the engine.
"""

from dataclasses import dataclass
from typing import Protocol

from app.voice.consent import MediaIdentity
from app.voice.ports import SpeechAudio


class TwinUnavailable(Exception):
    """No engine configured, no valid consent, or the engine failed; retry later or not at all."""


@dataclass(frozen=True)
class TwinVideo:
    data: bytes
    media_type: str  # e.g. "video/mp4"; the video carries the answer's audio track


class TalkingHeadEngine(Protocol):
    async def render(self, speech: SpeechAudio) -> TwinVideo: ...


class TalkingHead(Protocol):
    media_identity: MediaIdentity

    def check_current_consent(self) -> None: ...

    #: Shown to students next to every video; must say it is generated and whose likeness it is.
    video_label: str

    async def render(self, speech: SpeechAudio) -> TwinVideo: ...

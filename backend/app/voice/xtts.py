"""XTTS-v2 as the professor's cloned voice (VOICE_TTS_PROVIDER=clone, VOICE_CLONE_ENGINE=xtts).

Chosen by Developer A on 2026-12-06: Turkish is supported, it runs on the local GPU (the voice,
biometric data, never leaves the machine) and learns the voice zero-shot from a short recording.
Its weights are under the Coqui Public Model Licence: non-commercial use only.

XTTS needs its own Python environment (coqui-tts pins), so it runs as a helper process from that
environment (``xtts_worker.py``), loaded once and kept between answers. Consent and the label
are handled by ``ClonedVoiceTTS`` around this engine, as for any clone engine.
"""

import asyncio
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from app.voice.ports import SpeechAudio, VoiceUnavailable
from app.voice.process_worker import ProcessWorker


@dataclass(frozen=True)
class XttsOptions:
    python: Path  # the XTTS environment's interpreter, e.g. C:\twin\xtts\venv\Scripts\python.exe
    references: tuple[Path, ...]  # the professor's prepared recordings (WAV), kept outside Git
    language: str = "tr"
    timeout_seconds: float = 120.0
    worker_script: Path = field(default_factory=lambda: Path(__file__).with_name("xtts_worker.py"))

    def check(self) -> None:
        if not self.references:
            raise VoiceUnavailable("VOICE_XTTS_REFERENCE names no recording.")
        for path, what in (
            (self.python, "XTTS Python"),
            (self.worker_script, "XTTS worker script"),
            *((reference, "voice reference") for reference in self.references),
        ):
            if not path.is_file():
                raise VoiceUnavailable(f"{what} not found: {path}")


def references(value: str | None) -> tuple[Path, ...]:
    """VOICE_XTTS_REFERENCE: one WAV, several separated by ';', or a folder of WAVs."""
    paths: list[Path] = []
    for part in (value or "").split(";"):
        if not part.strip():
            continue
        path = Path(part.strip())
        paths.extend(sorted(path.glob("*.wav")) if path.is_dir() else [path])
    return tuple(paths)


class XttsVoice:
    def __init__(self, options: XttsOptions) -> None:
        options.check()
        command = [str(options.python), str(options.worker_script), "--language", options.language]
        for reference in options.references:
            command += ["--reference", str(reference)]
        self._worker = ProcessWorker(
            command,
            cwd=options.worker_script.parent,
            timeout_seconds=options.timeout_seconds,
            name="XTTS",
            error=VoiceUnavailable,
            timeout_message="The voice took too long to synthesize.",
            # Developer A accepted the Coqui Public Model Licence for this non-commercial
            # project; without this XTTS asks on stdin, which is the worker's request channel.
            env={**os.environ, "COQUI_TOS_AGREED": "1"},
        )
        self._one_at_a_time = asyncio.Lock()
        self._worker.warm_up_in_background()

    def _run(self, text: str) -> bytes:
        with tempfile.TemporaryDirectory(prefix="voice-") as tmp:
            out = Path(tmp) / "answer.wav"
            self._worker.request({"text": text, "out": str(out)})
            if not out.is_file():
                raise VoiceUnavailable("XTTS finished without writing audio.")
            return out.read_bytes()

    async def synthesize(self, text: str) -> SpeechAudio:
        async with self._one_at_a_time:
            data = await asyncio.to_thread(self._run, text)
        return SpeechAudio(data=data, media_type="audio/wav")

    def close(self) -> None:
        self._worker.close()


def build_xtts(_: dict[str, str | None]) -> XttsVoice:
    """ENGINES factory. Reads its own settings: the start-up code passes no options."""
    from app.core.config import get_settings

    settings = get_settings()
    if not settings.voice_xtts_python:
        raise VoiceUnavailable("VOICE_XTTS_PYTHON is not set.")
    return XttsVoice(
        XttsOptions(
            python=Path(settings.voice_xtts_python),
            references=references(settings.voice_xtts_reference),
            timeout_seconds=settings.voice_xtts_timeout_seconds,
        )
    )

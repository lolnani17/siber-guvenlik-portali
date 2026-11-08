"""Local speech providers: nothing leaves the machine.

- FasterWhisperSTT: Whisper via CTranslate2 (int8 on CPU). "small" is the smallest size
  that handles Turkish well; the model downloads once into the Hugging Face cache.
- PiperTTS: a generic Turkish Piper voice (.onnx + .onnx.json). It is NOT the professor's
  voice; the label says so until a consented clone replaces this adapter.

Models load lazily on first use and run in a worker thread; one request at a time per
model keeps an 8 GB laptop responsive next to the LLM.
"""

import asyncio
import io
import wave
from pathlib import Path

from app.voice.ports import AudioRejected, SpeechAudio, VoiceUnavailable
from app.voice.text import respell_for_turkish_voice, sentences


class FasterWhisperSTT:
    def __init__(self, model_size: str = "small", max_seconds: float = 60.0) -> None:
        self._model_size = model_size
        self._max_seconds = max_seconds
        self._model = None
        self._lock = asyncio.Lock()

    def _load(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:  # optional dependency: pip install -e ".[voice]"
                raise VoiceUnavailable("faster-whisper is not installed") from exc
            self._model = WhisperModel(self._model_size, device="cpu", compute_type="int8")
        return self._model

    def _run(self, audio: bytes) -> str:
        model = self._load()
        try:
            segments, info = model.transcribe(
                io.BytesIO(audio), language="tr", vad_filter=True, beam_size=1
            )
            if info.duration > self._max_seconds:
                raise AudioRejected("audio_too_long")
            return " ".join(segment.text.strip() for segment in segments).strip()
        except AudioRejected:
            raise
        except Exception as exc:  # undecodable container/codec
            raise AudioRejected("audio_undecodable") from exc

    async def transcribe(self, audio: bytes, content_type: str) -> str:
        if not audio:
            raise AudioRejected("audio_empty")
        async with self._lock:
            return await asyncio.to_thread(self._run, audio)


class PiperTTS:
    voice_label = "Genel Türkçe yapay ses (Hoca'nın sesi değildir)"

    def __init__(self, model_path: str, espeak_data_dir: str | None = None) -> None:
        self._model_path = Path(model_path)
        # espeak-ng keeps its data path in a 160-byte buffer; a longer path (deep venvs) makes
        # it silently fall back to the wheel's build-machine path and fail. Point this at a
        # short path or symlink to piper/espeak-ng-data if that happens.
        self._espeak_data_dir = espeak_data_dir
        self._voice = None
        self._lock = asyncio.Lock()

    def _load(self):
        if self._voice is None:
            try:
                from piper import PiperVoice
            except ImportError as exc:  # optional dependency: pip install -e ".[voice]"
                raise VoiceUnavailable("piper-tts is not installed") from exc
            if not self._model_path.is_file():
                raise VoiceUnavailable(f"Piper voice not found: {self._model_path}")
            options = {"espeak_data_dir": self._espeak_data_dir} if self._espeak_data_dir else {}
            self._voice = PiperVoice.load(str(self._model_path), **options)
        return self._voice

    def _run(self, text: str) -> bytes:
        voice = self._load()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            first = True
            for sentence in sentences(text):
                chunk = io.BytesIO()
                with wave.open(chunk, "wb") as part:
                    voice.synthesize_wav(respell_for_turkish_voice(sentence), part)
                chunk.seek(0)
                with wave.open(chunk, "rb") as part:
                    if first:
                        wav.setparams(part.getparams())
                        first = False
                    wav.writeframes(part.readframes(part.getnframes()))
            if first:  # nothing to say: a valid, empty WAV
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(22050)
        return buffer.getvalue()

    async def synthesize(self, text: str) -> SpeechAudio:
        async with self._lock:
            data = await asyncio.to_thread(self._run, text)
        return SpeechAudio(data=data, media_type="audio/wav")

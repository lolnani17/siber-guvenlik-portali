"""SadTalker (Apache-2.0) as a talking-head engine: one portrait + the answer's audio -> MP4.

SadTalker needs its own Python environment (old torch/numpy pins that do not fit this app), so
it runs as a separate process from its own checkout, one render at a time: a laptop GPU
(RTX 4060, 8 GB) holds one job. It is still part of this application, not a service: no port,
no queue. By default it is started per request and gone when the video is written; with
``worker=True`` (TWIN_SADTALKER_WORKER) one process keeps the models loaded between videos
(``sadtalker_worker.py``), which saves ~20 s of start-up per video on an RTX 4060.

Measured: ~30+ min for 12 s of speech on an M2 CPU, so a CUDA GPU is required in practice.
Setup and settings: docs/twin-avatar.md.
"""

import asyncio
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from app.twin.ports import TwinUnavailable, TwinVideo
from app.voice.ports import SpeechAudio
from app.voice.process_worker import ProcessWorker

_EXTENSIONS = {"audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3"}


@dataclass(frozen=True)
class SadTalkerOptions:
    python: Path  # SadTalker's own interpreter, e.g. C:\twin\SadTalker\venv\Scripts\python.exe
    repo_dir: Path  # the SadTalker checkout holding inference.py, checkpoints/ and gfpgan/
    source_image: Path  # the professor's prepared portrait (kept outside Git)
    size: int = 256  # 256 fits 8 GB VRAM; 512 is sharper and slower
    # Defaults measured on an RTX 4060 (docs/twin-avatar.md §4): crop fills the frame with the
    # face; without the enhancer a 300-character answer renders in about 1.5 minutes.
    preprocess: str = "crop"  # crop renders the face only; full keeps the whole photo
    still: bool = True  # less head motion, fewer artefacts
    enhancer: str | None = None  # "gfpgan" restores the face: sharper, about 2.5x slower
    timeout_seconds: float = 300.0
    worker: bool = False  # keep one SadTalker process with its models loaded between videos
    worker_script: Path = field(default_factory=lambda: Path(__file__).with_name("sadtalker_worker.py"))

    def check(self) -> None:
        for path, what in (
            (self.python, "SadTalker Python"),
            (self.repo_dir / "inference.py", "SadTalker inference.py"),
            (self.source_image, "portrait"),
            *([(self.worker_script, "SadTalker worker script")] if self.worker else []),
        ):
            if not path.is_file():
                raise TwinUnavailable(f"{what} not found: {path}")
        if self.size not in (256, 512):
            raise TwinUnavailable("TWIN_SADTALKER_SIZE must be 256 or 512.")
        if self.preprocess not in ("full", "crop", "extfull", "extcrop", "resize"):
            raise TwinUnavailable(f"Unknown TWIN_SADTALKER_PREPROCESS {self.preprocess!r}.")


def _worker(options: SadTalkerOptions) -> ProcessWorker:
    """SadTalker kept loaded between videos (sadtalker_worker.py, in SadTalker's own Python)."""
    command = [
        str(options.python), str(options.worker_script),
        "--source_image", str(options.source_image),
        "--size", str(options.size),
        "--preprocess", options.preprocess,
    ]  # fmt: skip
    if options.still:
        command.append("--still")
    if options.enhancer:
        command += ["--enhancer", options.enhancer]
    return ProcessWorker(
        command,
        cwd=options.repo_dir,
        timeout_seconds=options.timeout_seconds,
        name="SadTalker",
        error=TwinUnavailable,
        timeout_message="The avatar took too long to render.",
    )


class SadTalkerEngine:
    def __init__(self, options: SadTalkerOptions) -> None:
        options.check()
        self._options = options
        self._one_at_a_time = asyncio.Semaphore(1)
        self._worker = _worker(options) if options.worker else None
        if self._worker is not None:
            self._worker.warm_up_in_background()

    def close(self) -> None:
        if self._worker is not None:
            self._worker.close()

    def _command(self, audio: Path, out_dir: Path) -> list[str]:
        o = self._options
        command = [
            str(o.python), "inference.py",
            "--driven_audio", str(audio),
            "--source_image", str(o.source_image),
            "--result_dir", str(out_dir),
            "--size", str(o.size),
            "--preprocess", o.preprocess,
        ]  # fmt: skip
        if o.still:
            command.append("--still")
        if o.enhancer:
            command += ["--enhancer", o.enhancer]
        return command

    def _run(self, speech: SpeechAudio) -> bytes:
        with tempfile.TemporaryDirectory(prefix="twin-") as tmp:
            work = Path(tmp)
            audio = work / f"answer{_EXTENSIONS.get(speech.media_type, '.wav')}"
            audio.write_bytes(speech.data)
            if self._worker is not None:
                video = work / "answer.mp4"
                self._worker.request({"audio": str(audio), "out": str(video)})
                if not video.is_file():
                    raise TwinUnavailable("SadTalker finished without writing a video.")
                return video.read_bytes()
            out_dir = work / "out"
            try:
                # A list, never a shell string: no path or text reaches a shell.
                subprocess.run(
                    self._command(audio, out_dir),
                    cwd=self._options.repo_dir,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    timeout=self._options.timeout_seconds,
                    check=True,
                )
            except subprocess.TimeoutExpired as exc:
                raise TwinUnavailable("The avatar took too long to render.") from exc
            except subprocess.CalledProcessError as exc:
                # Only the tail: SadTalker's log holds paths, never the answer text.
                tail = (exc.stderr or b"")[-300:].decode("utf-8", "replace")
                raise TwinUnavailable(f"SadTalker failed: {tail}") from exc
            except OSError as exc:
                raise TwinUnavailable(f"SadTalker could not start: {exc}") from exc
            # SadTalker writes <result_dir>/<timestamp>.mp4 next to a working folder.
            videos = sorted(out_dir.glob("*.mp4"))
            if not videos:
                raise TwinUnavailable("SadTalker finished without writing a video.")
            return videos[-1].read_bytes()

    async def render(self, speech: SpeechAudio) -> TwinVideo:
        async with self._one_at_a_time:
            # A thread, not asyncio subprocesses: those fail under uvicorn --reload on Windows.
            data = await asyncio.to_thread(self._run, speech)
        return TwinVideo(data=data, media_type="video/mp4")

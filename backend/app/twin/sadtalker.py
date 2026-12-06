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
import collections
import json
import queue
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from app.twin.ports import TwinUnavailable, TwinVideo
from app.voice.ports import SpeechAudio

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


_EXITED = object()  # put on the reply queue when the worker's stdout closes


class _Worker:
    """One SadTalker process kept between videos. Thread-safe; a dead or stuck process is killed
    and replaced by a fresh one on the next request."""

    def __init__(self, options: SadTalkerOptions) -> None:
        self._options = options
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._replies: queue.Queue[object] = queue.Queue()
        self._log: collections.deque[str] = collections.deque(maxlen=20)
        self._stderr_reader: threading.Thread | None = None

    def _command(self) -> list[str]:
        o = self._options
        command = [
            str(o.python), str(o.worker_script),
            "--source_image", str(o.source_image),
            "--size", str(o.size),
            "--preprocess", o.preprocess,
        ]  # fmt: skip
        if o.still:
            command.append("--still")
        if o.enhancer:
            command += ["--enhancer", o.enhancer]
        return command

    @staticmethod
    def _pump(stream, sink, on_close=None) -> None:
        # Each reader is bound to its own process's queue, so a reader of a killed process can
        # never put its end marker into the queue of the process that replaced it.
        for line in stream:
            sink(line)
        if on_close is not None:
            on_close()

    def _wait(self, timeout: float) -> dict:
        while True:
            try:
                reply = self._replies.get(timeout=timeout)
            except queue.Empty:
                self._stop()
                raise TwinUnavailable("The avatar took too long to render.") from None
            if reply is _EXITED:
                self._stop()
                if self._stderr_reader is not None:
                    self._stderr_reader.join(timeout=5)  # its last lines say why it stopped
                # Only the tail: SadTalker's log holds paths, never the answer text.
                raise TwinUnavailable(f"SadTalker stopped: {''.join(self._log)[-300:]}")
            try:
                message = json.loads(str(reply))
            except ValueError:
                continue  # a stray line on stdout; the reply follows
            if isinstance(message, dict):
                return message

    def _start(self) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        self._replies = queue.Queue()
        self._log = collections.deque(maxlen=20)  # a fresh log, like the queue: see _pump
        try:
            # A list, never a shell string: no path or text reaches a shell.
            self._process = subprocess.Popen(
                self._command(),
                cwd=self._options.repo_dir,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            raise TwinUnavailable(f"SadTalker could not start: {exc}") from exc
        replies = self._replies
        threading.Thread(
            target=self._pump, args=(self._process.stdout, replies.put, lambda: replies.put(_EXITED)), daemon=True
        ).start()
        # stderr must be drained or SadTalker's progress bars fill the pipe and block it.
        self._stderr_reader = threading.Thread(
            target=self._pump, args=(self._process.stderr, self._log.append), daemon=True
        )
        self._stderr_reader.start()
        if not self._wait(self._options.timeout_seconds).get("ready"):
            self._stop()
            raise TwinUnavailable("SadTalker did not report ready.")

    def _stop(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        if process.poll() is None:
            if sys.platform == "win32":
                # A venv's python.exe is a launcher that starts the real interpreter as a child;
                # killing the launcher alone would leave SadTalker running on the GPU.
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
                )  # fmt: skip
            process.kill()
            process.wait(timeout=10)
        if process.stdin is not None:
            try:
                process.stdin.close()  # anything still holding the pipe sees end of input
            except OSError:
                pass

    def warm_up(self) -> None:
        """Load the models before the first student asks; a failure here is retried on demand."""
        try:
            with self._lock:
                self._start()
        except TwinUnavailable:
            pass

    def render(self, audio: Path, out: Path) -> None:
        with self._lock:
            self._start()
            assert self._process is not None and self._process.stdin is not None
            try:
                self._process.stdin.write(json.dumps({"audio": str(audio), "out": str(out)}) + "\n")
                self._process.stdin.flush()
            except OSError as exc:
                self._stop()
                raise TwinUnavailable(f"SadTalker stopped: {exc}") from exc
            reply = self._wait(self._options.timeout_seconds)
        if not reply.get("ok"):
            raise TwinUnavailable(f"SadTalker failed: {reply.get('error', '')[:300]}")

    def close(self) -> None:
        with self._lock:
            self._stop()


class SadTalkerEngine:
    def __init__(self, options: SadTalkerOptions) -> None:
        options.check()
        self._options = options
        self._one_at_a_time = asyncio.Semaphore(1)
        self._worker = _Worker(options) if options.worker else None
        if self._worker is not None:
            threading.Thread(target=self._worker.warm_up, daemon=True).start()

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
                self._worker.render(audio, video)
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

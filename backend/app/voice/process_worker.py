"""A long-lived helper process that keeps a model loaded and answers one request at a time.

The digital twin's models (SadTalker for the face, XTTS for the professor's voice) need their own
Python environments with pins that do not fit this app, and take 10-20 s to load. Instead of a
fresh process per request, one process is kept: it loads once, then reads requests from stdin
and writes replies to stdout, one JSON object per line:

    stdout  {"ready": true}            once the model is loaded
    stdin   {...request...}            one at a time
    stdout  {"ok": true, ...} | {"ok": false, "error": "<short reason>"}

The helper exits when its stdin closes, so it never outlives the portal that started it. A
helper that crashes or exceeds the timeout is killed (the whole process tree on Windows) and a
fresh one starts on the next request. Still part of this application: no port, no queue.
"""

import collections
import json
import queue
import subprocess
import sys
import threading
from pathlib import Path

_EXITED = object()  # put on the reply queue when the helper's stdout closes


class ProcessWorker:
    def __init__(
        self,
        command: list[str],
        *,
        cwd: Path,
        timeout_seconds: float,
        name: str,
        error: type[Exception],
        timeout_message: str,
        env: dict[str, str] | None = None,
    ) -> None:
        self._command = command
        self._cwd = cwd
        self._timeout = timeout_seconds
        self._name = name
        self._error = error
        self._timeout_message = timeout_message
        self._env = env
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._replies: queue.Queue[object] = queue.Queue()
        self._log: collections.deque[str] = collections.deque(maxlen=20)
        self._stderr_reader: threading.Thread | None = None

    @staticmethod
    def _pump(stream, sink, on_close=None) -> None:
        # Each reader is bound to its own process's queue and log, so a reader of a killed
        # process can never write into those of the process that replaced it.
        for line in stream:
            sink(line)
        if on_close is not None:
            on_close()

    def _wait(self) -> dict:
        while True:
            try:
                reply = self._replies.get(timeout=self._timeout)
            except queue.Empty:
                self._stop()
                raise self._error(self._timeout_message) from None
            if reply is _EXITED:
                self._stop()
                if self._stderr_reader is not None:
                    self._stderr_reader.join(timeout=5)  # its last lines say why it stopped
                # Only the tail: the helper's log holds paths, never the user's text.
                raise self._error(f"{self._name} stopped: {''.join(self._log)[-300:]}")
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
        self._log = collections.deque(maxlen=20)
        try:
            # A list, never a shell string: no path or text reaches a shell.
            self._process = subprocess.Popen(
                self._command,
                cwd=self._cwd,
                env=self._env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            raise self._error(f"{self._name} could not start: {exc}") from exc
        replies = self._replies
        threading.Thread(
            target=self._pump,
            args=(self._process.stdout, replies.put, lambda: replies.put(_EXITED)),
            daemon=True,
        ).start()
        # stderr must be drained or progress bars fill the pipe and block the helper.
        self._stderr_reader = threading.Thread(
            target=self._pump, args=(self._process.stderr, self._log.append), daemon=True
        )
        self._stderr_reader.start()
        if not self._wait().get("ready"):
            self._stop()
            raise self._error(f"{self._name} did not report ready.")

    def _stop(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        if process.poll() is None:
            if sys.platform == "win32":
                # A venv's python.exe is a launcher that starts the real interpreter as a child;
                # killing the launcher alone would leave the model running on the GPU.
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
        """Load the model before the first request; a failure here is retried on demand."""
        try:
            with self._lock:
                self._start()
        except self._error:
            pass

    def warm_up_in_background(self) -> None:
        threading.Thread(target=self.warm_up, daemon=True).start()

    def request(self, message: dict) -> dict:
        with self._lock:
            self._start()
            assert self._process is not None and self._process.stdin is not None
            try:
                self._process.stdin.write(json.dumps(message) + "\n")
                self._process.stdin.flush()
            except OSError as exc:
                self._stop()
                raise self._error(f"{self._name} stopped: {exc}") from exc
            reply = self._wait()
        if not reply.get("ok"):
            raise self._error(f"{self._name} failed: {str(reply.get('error', ''))[:300]}")
        return reply

    def close(self) -> None:
        with self._lock:
            self._stop()

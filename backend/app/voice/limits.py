"""Per-student limit on voice requests. Transcription and synthesis run on the CPU one at a
time, so one student could otherwise keep everyone else waiting.

Held in memory: the app is a single process (AGENTS.md), and a restart only forgives a minute.
"""

import time
from collections import deque
from collections.abc import Callable

WINDOW_SECONDS = 60.0


class VoiceRateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._calls: dict[str, deque[float]] = {}

    def retry_after(self, key: str, per_minute: int) -> int | None:
        """Count this request, or return the seconds to wait if the limit is already reached."""
        now = self._clock()
        calls = self._calls.setdefault(key, deque())
        while calls and now - calls[0] >= WINDOW_SECONDS:
            calls.popleft()
        if len(calls) >= per_minute:
            return max(1, int(WINDOW_SECONDS - (now - calls[0])) + 1)
        calls.append(now)
        return None

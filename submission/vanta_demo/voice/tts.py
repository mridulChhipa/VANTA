"""Talk-back with Windows' built-in SAPI voice (pyttsx3). Runs on its own thread so it never blocks an
action. While it speaks, `speaking` is set and the listener ignores the mic (no echo cancellation tonight)."""
from __future__ import annotations

import queue
import threading
import time


class Speaker:
    def __init__(self, rate: int = 190, enabled: bool = True):
        self.enabled = enabled
        self.speaking = threading.Event()
        self._q: queue.Queue[str | None] = queue.Queue()
        self._rate = rate
        self.muted_until = 0.0
        if enabled:
            threading.Thread(target=self._run, name="tts", daemon=True).start()

    def say(self, text: str) -> None:
        if self.enabled and text:
            self.speaking.set()          # set immediately so the mic is muted before audio starts
            self._q.put(text)

    def mic_muted(self) -> bool:
        return self.speaking.is_set() or time.monotonic() < self.muted_until

    def _run(self) -> None:
        import comtypes
        comtypes.CoInitialize()
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", self._rate)
        while True:
            text = self._q.get()
            if text is None:
                return
            self.speaking.set()
            try:
                engine.say(text)
                engine.runAndWait()
            finally:
                if self._q.empty():
                    self.muted_until = time.monotonic() + 0.25   # let the room's echo die down
                    self.speaking.clear()

    def close(self) -> None:
        self._q.put(None)

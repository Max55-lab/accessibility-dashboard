from __future__ import annotations
import threading
from typing import Optional


class SpeechOutput:
    """Local TTS wrapper (pyttsx3/SAPI5 on Windows). No network calls."""

    def __init__(self, rate: int = 170) -> None:
        self.engine = None
        self.error = ""
        self._lock = threading.Lock()
        try:
            import pyttsx3  # type: ignore

            self.engine = pyttsx3.init()
            self.engine.setProperty("rate", int(rate))
        except Exception as exc:
            self.error = str(exc)

    @property
    def available(self) -> bool:
        return self.engine is not None

    def set_rate(self, rate: int) -> None:
        if self.engine is None:
            return
        try:
            self.engine.setProperty("rate", int(rate))
        except Exception:
            pass

    def speak(self, text: str) -> None:
        if self.engine is None:
            raise RuntimeError(self.error or "Text-to-speech engine unavailable.")

        def _worker() -> None:
            with self._lock:
                try:
                    self.engine.stop()
                    self.engine.say(str(text)[:4000])
                    self.engine.runAndWait()
                except Exception:
                    pass

        threading.Thread(target=_worker, daemon=True).start()

    def stop(self) -> None:
        if self.engine is None:
            return
        try:
            self.engine.stop()
        except Exception:
            pass

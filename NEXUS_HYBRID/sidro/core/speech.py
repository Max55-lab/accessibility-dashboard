from __future__ import annotations
import re
import threading
from typing import Optional

from sidro.core.bcs import BCS_SPEECH_TAGS

_LANGUAGE_TAG = re.compile(
    r"(?<![a-z])(" + "|".join(re.escape(tag) for tag in BCS_SPEECH_TAGS) + r")(?![a-z])"
)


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

    def set_language(self, bcs: bool) -> bool:
        """Prefer a Bosnian/Croatian/Serbian voice; keeps the current one if none exists.

        Returns True when a matching voice was found (or English was requested).
        """
        if self.engine is None:
            return not bcs
        try:
            voices = self.engine.getProperty("voices") or []
        except Exception:
            return not bcs
        if not bcs:
            return True
        for voice in voices:
            parts = [str(getattr(voice, "id", "")), str(getattr(voice, "name", ""))]
            for language in getattr(voice, "languages", []) or []:
                try:
                    parts.append(bytes(language).decode("utf-8", errors="ignore"))
                except Exception:
                    parts.append(str(language))
            haystack = " ".join(parts).lower().replace("_", "-")
            if _LANGUAGE_TAG.search(haystack):
                try:
                    self.engine.setProperty("voice", voice.id)
                    return True
                except Exception:
                    continue
        return False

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

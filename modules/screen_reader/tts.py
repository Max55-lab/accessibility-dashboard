"""Text-to-speech helper following the pluggable idea behind speakable.

Uses ``pyttsx3`` (offline, cross-platform) when installed.  If unavailable the
engine silently no-ops but still publishes the spoken text on the bus, so the
GUI can display it -- the rest of the dashboard keeps working.
"""

from __future__ import annotations

import threading
from typing import Any, Optional

from core.event_bus import EventBus


class SpeechEngine:
    def __init__(
        self,
        bus: EventBus,
        rate: int = 170,
        volume: float = 1.0,
        external: Any = None,
    ) -> None:
        self.bus = bus
        self.rate = rate
        self.volume = volume
        self.enabled = True
        self.available = False
        self.external = external  # SpeechBridge or any object with speak()/cancel()
        self._engine: Any = None
        self._lock = threading.RLock()
        self._initialize()

    def _initialize(self) -> None:
        try:
            import pyttsx3

            self._engine = pyttsx3.init()
            self._engine.setProperty("rate", self.rate)
            self._engine.setProperty("volume", self.volume)
            self.available = True
        except Exception as exc:
            self.bus.warning("Screen Reader", f"Text-to-speech unavailable: {exc}")

    def say(self, text: str, interrupt: bool = True, critical: bool = False) -> None:
        if not text:
            return
        self.bus.publish("reader.spoken", {"text": text, "critical": critical})
        if not self.enabled:
            return
        # An already-running NVDA/Orca/JAWS/VoiceOver owns the audio channel.
        # Speaking through it and returning prevents a second, local voice.
        # The bridge sends only critical JAWS/VoiceOver messages back here.
        if self.external is not None:
            try:
                if getattr(self.external, "supports_critical", False):
                    handled = self.external.speak(text, critical=critical)
                else:
                    handled = self.external.speak(text)
                if handled:
                    return
            except Exception as exc:  # a broken bridge must not silence the app
                self.bus.warning("Screen Reader", f"Speech bridge failed: {exc}")
        if self._engine is None:
            return
        with self._lock:
            try:
                if interrupt:
                    self._engine.stop()
                self._engine.say(text)
                self._engine.runAndWait()
            except Exception as exc:  # pragma: no cover - audio backend dependent
                self.bus.warning("Screen Reader", f"Speech failed: {exc}")

    def cancel(self) -> None:
        """Used by the panic key to stop any in-flight announcement."""

        if self.external is not None:
            try:
                self.external.cancel()
            except Exception:  # pragma: no cover
                pass
        with self._lock:
            if self._engine is not None:
                try:
                    self._engine.stop()
                except Exception:  # pragma: no cover
                    pass

    def configure(self, rate: int, volume: float) -> None:
        self.rate, self.volume = rate, volume
        if self._engine is not None:
            try:
                self._engine.setProperty("rate", self.rate)
                self._engine.setProperty("volume", self.volume)
            except Exception:  # pragma: no cover
                pass

    def shutdown(self) -> None:
        with self._lock:
            if self._engine is not None:
                try:
                    self._engine.stop()
                except Exception:  # pragma: no cover
                    pass
                self._engine = None

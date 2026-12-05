""""Learn my voice": per-user confidence threshold and correction feedback.

Vosk returns a confidence-like score in some recogniser versions; when it does
not, the length/word overlap with the recognised command is used as a weak
proxy.  Corrections ("Čuo sam: X · Ponovi?") let the user train a small local
mapping from misheard text to the intended command, saved as JSON.  No audio is
stored.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.event_bus import EventBus


def _number(value: Any, default: float) -> float:
    """Read a persisted number without letting a corrupt file crash startup."""

    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


class VoiceAdaptation:
    """Local confidence tuning plus misrecognition corrections."""

    def __init__(self, bus: EventBus, path: str = "assets/voice_adapt.json") -> None:
        self.bus = bus
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        data = self._load()
        self.threshold = max(0.05, min(0.95, _number(data.get("threshold"), 0.45)))
        corrections = data.get("corrections")
        self.corrections: Dict[str, str] = {
            str(k): str(v) for k, v in dict(corrections).items()
        } if isinstance(corrections, dict) else {}
        self.samples = max(0, int(_number(data.get("samples"), 0)))
        self._pending: Optional[str] = None
        self._unsubscribe = (
            bus.subscribe("voice.confidence", self._on_confidence),
            bus.subscribe("voice.correction", self._on_correction),
            bus.subscribe("voice.threshold", self._on_threshold),
        )

    # ------------------------------------------------------------------
    def _load(self) -> Dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError, TypeError):
            return {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(
                    {"threshold": self.threshold, "corrections": self.corrections, "samples": self.samples},
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            self.bus.warning("Voice adaptation", f"Could not save training data: {exc}")

    def clear(self) -> None:
        self.threshold = 0.45
        self.corrections.clear()
        self.samples = 0
        self.save()

    def apply(self, text: str, confidence: float) -> Tuple[str, bool]:
        """Return (possibly corrected text, accepted).

        `accepted=False` asks the caller to show ``Čuo sam: ... · Ponovi?``
        instead of executing a low-confidence command.
        """

        heard = str(text or "").strip()
        if heard in self.corrections:
            corrected = self.corrections[heard]
            self.bus.publish("voice.corrected", {"heard": heard, "intended": corrected})
            return corrected, True
        accepted = float(confidence) >= self.threshold
        if not accepted:
            self._pending = heard
            self.bus.publish(
                "voice.review",
                {"text": heard, "confidence": round(float(confidence), 2), "threshold": self.threshold},
            )
            self.bus.publish("reader.say", {"text": f"Čuo sam: {heard}. Ponovi?"})
        return heard, accepted

    def learn(self, heard: str, intended: str) -> None:
        heard, intended = str(heard or "").strip(), str(intended or "").strip()
        if not heard or not intended:
            return
        self.corrections[heard] = intended
        self.samples += 1
        # Slightly tighten the threshold as the user teaches the system, but
        # never make it unusably strict.
        self.threshold = max(0.25, min(0.85, self.threshold + 0.01))
        self._pending = None
        self.save()
        self.bus.publish("voice.learned", {"heard": heard, "intended": intended})

    def _on_confidence(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            value = _number(payload.get("threshold", self.threshold), self.threshold)
            self.threshold = max(0.05, min(0.95, value))
            self.save()

    def _on_correction(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            self.learn(payload.get("heard", self._pending or ""), payload.get("intended", ""))

    def _on_threshold(self, topic: str, payload: Any) -> None:
        value = payload.get("threshold") if isinstance(payload, dict) else payload
        if value is not None:
            self._on_confidence(topic, {"threshold": value})

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()

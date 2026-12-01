"""Gaze keyboard with small local word prediction.

The keyboard is a grid of keys that can be dwelled with the eyes or selected
with a switch.  Suggestions are computed from a local frequency list plus any
words the user has typed before (saved under ``assets/gaze_words.json``).  There
is no network call and no cloud language model: predictions are intentionally
simple, transparent and fully offline.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

from core.event_bus import EventBus

COMMON_WORDS: tuple[str, ...] = (
    "ja", "ti", "mi", "vi", "ono", "ovo", "to", "i", "a", "ali", "ili", "da", "ne",
    "molim", "hvala", "izbriši", "otvori", "zatvori", "klikni", "napiši", "skroluj",
    "gore", "dole", "levo", "desno", "sredina", "zadatak", "snimi", "pusti", "pomoć",
    "hello", "please", "thanks", "yes", "no", "click", "open", "close", "type", "scroll",
)


class GazeKeyboard:
    """Maintains the current text buffer and offers ranked word predictions."""

    def __init__(self, bus: EventBus, path: str = "assets/gaze_words.json") -> None:
        self.bus = bus
        self.path = Path(path).expanduser()
        if not self.path.is_absolute():
            self.path = Path(__file__).resolve().parents[1] / self.path
        self.text = ""
        self.custom_words: List[str] = self._load()
        self._unsubscribe = (
            bus.subscribe("keyboard.append", self._on_append),
            bus.subscribe("keyboard.clear", lambda topic, payload: self.clear()),
            bus.subscribe("keyboard.predict", self._on_predict),
        )

    def _load(self) -> List[str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [str(item) for item in data if str(item).strip()][:500]
        except (OSError, ValueError, TypeError):
            pass
        return []

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.custom_words, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            self.bus.warning("Gaze keyboard", f"Could not save learned words: {exc}")

    @staticmethod
    def current_word(text: str) -> str:
        return re.split(r"\s+", str(text or "").rstrip())[-1] if str(text or "").rstrip() else ""

    def predict(self, limit: int = 6) -> List[str]:
        prefix = self.current_word(self.text).casefold()
        if not prefix:
            return list(COMMON_WORDS[:limit])
        candidates = list(dict.fromkeys((*self.custom_words, *COMMON_WORDS)))
        ranked = [word for word in candidates if word.casefold().startswith(prefix)]
        # Prefer recently learned words, then shorter (usually more common) ones.
        ranked.sort(key=lambda word: (word.casefold() not in {w.casefold() for w in self.custom_words[:20]}, len(word)))
        return ranked[: max(1, limit)]

    def append(self, text: str) -> None:
        value = str(text or "")
        if not value:
            return
        if value == " ":
            word = self.current_word(self.text)
            if word and word not in self.custom_words:
                self.custom_words.insert(0, word)
                self.custom_words = self.custom_words[:500]
                self.save()
        self.text = (self.text + value)[-500:]
        self.bus.publish("keyboard.text", {"text": self.text, "predictions": self.predict()})

    def complete(self, word: str) -> None:
        """Replace the unfinished word with a predicted one."""

        selected = str(word or "")
        if not selected:
            return
        split = re.split(r"(\s+)", self.text)
        if split and split[-1].strip():
            split[-1] = selected
            self.text = "".join(split)
        else:
            self.text += selected
        self.append(" ")

    def clear(self) -> None:
        self.text = ""
        self.bus.publish("keyboard.text", {"text": "", "predictions": self.predict()})

    def submit(self) -> str:
        text = self.text.strip()
        if text:
            self.bus.publish(
                "action.execute",
                {"kind": "type", "module": "gaze_keyboard", "kwargs": {"text": text}},
            )
        self.clear()
        return text

    def shutdown(self) -> None:
        for unsubscribe in self._unsubscribe:
            unsubscribe()

    def _on_append(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            value = payload.get("text", "")
        else:
            value = payload
        if value == "PREDICT":
            predictions = self.predict()
            if predictions:
                self.complete(predictions[0])
        else:
            self.append(str(value or ""))

    def _on_predict(self, topic: str, payload: Any) -> None:
        self.bus.publish("keyboard.predictions", {"items": self.predict()})

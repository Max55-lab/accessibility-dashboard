"""Local OCR fallback for applications without an accessibility tree.

This service never replaces the native UIA/AT-SPI/AX backends.  It is used only
when those backends expose no controls (canvas-heavy programs, legacy apps, or
the Qt fallback that can only see the dashboard itself).  Tesseract runs
locally; no screenshot or recognised text is uploaded anywhere.

Python dependency ``pytesseract`` and the Tesseract binary are optional.  When
either is missing the engine reports it once through ``EventBus.warning`` and
returns an empty list, so App Controls keeps working with whatever native tree
exists.  Languages are configurable, with Bosnian/Croatian/Serbian first and
English as a fallback.
"""

from __future__ import annotations

import importlib.util
import shutil
import threading
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from core.event_bus import EventBus

DEFAULT_LANGUAGES = "bos+hrv+srp_latn+eng"


@dataclass
class OcrWord:
    """One recognised word with its physical screen rectangle."""

    text: str
    left: int
    top: int
    width: int
    height: int
    confidence: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "left": self.left,
            "top": self.top,
            "width": self.width,
            "height": self.height,
            "confidence": self.confidence,
        }


class OcrEngine:
    """Thin, defensive wrapper around Tesseract's ``image_to_data``."""

    def __init__(
        self,
        bus: EventBus,
        languages: str = DEFAULT_LANGUAGES,
        min_confidence: float = 30.0,
    ) -> None:
        self.bus = bus
        self.languages = str(languages or DEFAULT_LANGUAGES)
        self.min_confidence = float(min_confidence)
        self._warned = False
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    @staticmethod
    def binary_available() -> bool:
        """True when the Tesseract executable is on PATH."""

        return shutil.which("tesseract") is not None

    @staticmethod
    def module_available() -> bool:
        return importlib.util.find_spec("pytesseract") is not None

    def available(self) -> bool:
        ready = self.binary_available() and self.module_available()
        if not ready and not self._warned:
            self._warned = True
            missing = []
            if not self.binary_available():
                missing.append("Tesseract binary (install tesseract-ocr)")
            if not self.module_available():
                missing.append("pytesseract (pip install pytesseract)")
            self.bus.warning("OCR", "Local OCR unavailable: " + "; ".join(missing))
        return ready

    def installed_languages(self) -> List[str]:
        """Languages actually installed on this machine, best effort."""

        if not self.available():
            return []
        try:
            import pytesseract

            return list(pytesseract.get_languages(config=""))
        except Exception as exc:  # an old Tesseract build may reject the query
            self.bus.warning("OCR", f"Could not list Tesseract languages: {exc}")
            return []

    def effective_languages(self) -> str:
        """Intersect configured languages with installed ones ("eng" fallback)."""

        installed = self.installed_languages()
        if not installed:
            return self.languages or "eng"
        wanted = [part.strip() for part in self.languages.replace("+", " ").split() if part.strip()]
        usable = [lang for lang in wanted if lang in installed]
        if not usable:
            usable = ["eng"] if "eng" in installed else installed[:1]
        return "+".join(usable) if usable else "eng"

    @staticmethod
    def grab_screen() -> Any:
        """Capture the primary screen with PIL (already used for demo capture)."""

        from PIL import ImageGrab  # type: ignore

        return ImageGrab.grab()

    def recognize(self, image: Any = None) -> List[OcrWord]:
        """Return recognised words, never raising on a missing dependency."""

        if not self.available():
            return []
        try:
            import pytesseract

            source = image if image is not None else self.grab_screen()
            data = pytesseract.image_to_data(
                source,
                lang=self.effective_languages(),
                config="--psm 11",  # sparse text: buttons, labels, menu items
                output_type=pytesseract.Output.DICT,
            )
        except Exception as exc:
            self.bus.warning("OCR", f"Recognition failed: {exc}")
            return []

        words: List[OcrWord] = []
        with self._lock:
            for index, raw in enumerate(data.get("text", []) or []):
                text = " ".join(str(raw or "").split())
                if not text:
                    continue
                try:
                    confidence = float(data.get("conf", [0] * (index + 1))[index])
                except (TypeError, ValueError, IndexError):
                    confidence = 0.0
                if confidence < self.min_confidence:
                    continue
                try:
                    left = int(data["left"][index])
                    top = int(data["top"][index])
                    width = int(data["width"][index])
                    height = int(data["height"][index])
                except (KeyError, TypeError, ValueError, IndexError):
                    continue
                words.append(OcrWord(text, left, top, width, height, confidence))
        return words

    def elements(self) -> List[Dict[str, Any]]:
        """Convert recognised words into UI-tree-compatible dictionaries."""

        return [
            {
                "label": word.text,
                "name": word.text,
                "role": "text",
                "rect": [word.left, word.top, word.width, word.height],
                "backend": "ocr",
                "confidence": round(word.confidence, 1),
            }
            for word in self.recognize()
        ]

    def find(self, text: str) -> Optional[OcrWord]:
        """Find a recognised word by (case-insensitive) visible text."""

        needle = " ".join(str(text or "").split()).casefold()
        if not needle:
            return None
        for word in self.recognize():
            if needle in word.text.casefold():
                return word
        return None

    def configure(self, settings: Dict[str, Any]) -> None:
        if "languages" in settings:
            self.languages = str(settings["languages"] or DEFAULT_LANGUAGES)
        if "min_confidence" in settings:
            self.min_confidence = max(0.0, min(100.0, float(settings["min_confidence"])))
        self._warned = False

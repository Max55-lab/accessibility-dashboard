"""AppControl -- drive the controls of *any* active application.

Unlike an app-specific macro pack, this adapter never stores a list of program
names.  It asks the native accessibility backend (UIA on Windows, AT-SPI on
Linux, AX on macOS, Qt/OCR fallback otherwise) for the current control tree and
exposes those controls as:

* a searchable list in the GUI,
* ``klikni <ime>`` voice commands,
* switch-scan targets,
* gaze dwell targets on the overlay.

All real actions are delegated to ``ActionExecutor`` so safety, dry-run,
verification and undo behave identically no matter which module asked.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from core.module_base import ModuleBase
from core.services import SERVICES

DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "max_targets": 8,          # progressive disclosure: show a few, offer "more"
    "search_limit": 200,
    "auto_refresh_on_focus": True,
    # OCR is an opt-in fallback: it captures the screen locally (never uploaded)
    # and adds recognised text as clickable targets when a native tree is thin.
    "ocr_enabled": False,
    "ocr_languages": "bos+hrv+srp_latn+eng",
    "ocr_min_confidence": 30,
}


@dataclass
class OcrTarget:
    """A recognised word exposed through the same shape as a UI element.

    Keeping this tiny local type avoids importing the screen-reader adapter;
    adapters stay independent and talk only through the bus/executor.
    """

    name: str
    rect: Tuple[int, int, int, int]
    backend: str = "ocr"
    role: str = "text"

    @property
    def label(self) -> str:
        return self.name

_VERB_PREFIXES = (
    "klikni", "klik", "aktiviraj", "izaberi", "odaberi", "open", "press",
    "invoke", "dugme", "button", "the",
)


class AppControl(ModuleBase):
    """Reads the active UI tree and invokes its controls through the executor."""

    module_id = "app_control"
    display_name = "App Controls"
    description = (
        "Reads every control of the active window (UIA/AT-SPI/AX + fallback) "
        "and lets voice, gaze or switch activate it by name."
    )
    CAPABILITIES = ("ui-tree", "invoke", "voice", "gaze", "switch", "undo")

    def __init__(self, bus: Any, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(bus, config)
        self._elements: List[Any] = []
        self._lock = threading.RLock()
        self._executor = SERVICES.get("action_executor")
        self._history = SERVICES.get("action_history")
        self._ocr: Any = None
        self._unsubscribe = (
            bus.subscribe("ui.tree.request", self._on_tree_request),
            bus.subscribe("ui.invoke", self._on_invoke),
            bus.subscribe("ui.command", self._on_command),
            bus.subscribe("ui.read_screen", self._on_read_screen),
            bus.subscribe("app.focused", self._on_focus_change),
            bus.subscribe("safety.state", self._on_safety),
        )

    # ------------------------------------------------------------------
    # ModuleBase API
    # ------------------------------------------------------------------
    def default_settings(self) -> Dict[str, Any]:
        return dict(DEFAULTS)

    def start(self) -> None:
        # Safety settings (dry run, confirmation, verification) are global and
        # are owned by ActionExecutor -- see main.py / Settings.  This adapter
        # only reads the UI tree and routes invocations through that executor.
        self._ensure_executor()
        self.refresh(background=False)
        self.log.info("App control started (%s elements)", len(self._elements))

    def stop(self) -> None:
        with self._lock:
            self._elements.clear()

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)
        if self._ocr is not None:
            self._ocr.configure(
                {
                    "languages": self.effective_settings().get("ocr_languages", ""),
                    "min_confidence": self.effective_settings().get("ocr_min_confidence", 30),
                }
            )
        self.emit("app_control.settings", {"settings": self.effective_settings()})

    def health(self) -> Dict[str, Any]:
        ocr_state = "on" if self.effective_settings().get("ocr_enabled", False) else "off"
        return {
            "healthy": bool(self._elements),
            "details": f"{len(self._elements)} UI controls available (OCR {ocr_state})",
            "capabilities": list(self.capabilities()),
        }

    # ------------------------------------------------------------------
    # UI tree access
    # ------------------------------------------------------------------
    def refresh(self, background: bool = True) -> List[Dict[str, Any]]:
        """Re-read the active window's accessibility tree."""

        if background:
            thread = threading.Thread(target=self._refresh_sync, name="AppControl-Refresh", daemon=True)
            thread.start()
            return self.element_dicts()
        return self._refresh_sync()

    def _ensure_ocr(self) -> Any:
        """Reuse the shared local OCR engine or create one on first use."""

        if self._ocr is None:
            engine = SERVICES.get("ocr")
            if engine is None:
                from core.ocr import OcrEngine

                engine = OcrEngine(self.bus)
                SERVICES.register("ocr", engine)
            self._ocr = engine
        self._ocr.configure(
            {
                "languages": self.effective_settings().get("ocr_languages", ""),
                "min_confidence": self.effective_settings().get("ocr_min_confidence", 30),
            }
        )
        return self._ocr

    def _refresh_sync(self) -> List[Dict[str, Any]]:
        try:
            from modules.screen_reader.backends import create_backend

            backend = create_backend("auto")
            elements = list(backend.elements())
            # OCR is deliberately additive: native controls keep priority, while
            # text drawn by canvas/legacy programs becomes a clickable target.
            if self.effective_settings().get("ocr_enabled", False):
                for word in self._ensure_ocr().recognize():
                    elements.append(
                        OcrTarget(word.text, (word.left, word.top, word.width, word.height))
                    )
            limit = int(self.effective_settings().get("search_limit", 200))
            with self._lock:
                self._elements = list(elements[:limit])
            self.emit(
                "ui.tree",
                {
                    "elements": self.element_dicts(),
                    "total": len(self._elements),
                    "backend": getattr(backend, "name", "unknown"),
                },
            )
        except Exception as exc:
            self.bus.warning("App Controls", f"UI tree unavailable: {exc}")
        return self.element_dicts()

    def elements(self, limit: Optional[int] = None) -> List[Any]:
        with self._lock:
            items = list(self._elements)
        if limit is None:
            limit = int(self.effective_settings().get("max_targets", 8))
        return items[: max(1, int(limit))]

    def element_dicts(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        return [
            {
                "label": getattr(element, "label", ""),
                "name": getattr(element, "name", ""),
                "role": getattr(element, "role", ""),
                "rect": list(getattr(element, "rect", (0, 0, 0, 0))),
                "backend": getattr(element, "backend", ""),
            }
            for element in self.elements(limit or int(self.effective_settings().get("search_limit", 200)))
        ]

    def switch_targets(self) -> List[Dict[str, Any]]:
        """Targets for Switch Access (uses the progressive-disclosure limit)."""

        return [
            {"label": getattr(element, "label", ""), "element": element, "backend": getattr(element, "backend", "")}
            for element in self.elements()
        ]

    @staticmethod
    def _normalize(text: str) -> str:
        value = re.sub(r"^(?:%s)\s+" % "|".join(_VERB_PREFIXES), "", str(text or ""), flags=re.IGNORECASE)
        return " ".join(value.split()).casefold()

    def resolve(self, name: str) -> Optional[Any]:
        """Find a control by spoken/visible name; **reject ambiguity**.

        Matching order: unique exact, then unique prefix, then unique
        substring.  Requires ``len >= 2`` and returns ``None`` when a stage
        yields **more than one** candidate (never silently picks the first,
        which is what makes voice/eye activation mis-fire).  Falls back to the
        next stage only when a stage is empty.
        """

        needle = self._normalize(name)
        if len(needle) < 2:
            return None
        candidates = self.elements(int(self.effective_settings().get("search_limit", 200)))
        labels = [(element, self._normalize(getattr(element, "label", ""))) for element in candidates]

        exact = [element for element, label in labels if label == needle]
        if len(exact) == 1:
            return exact[0]
        if len(exact) > 1:
            return None
        prefix = [element for element, label in labels if label.startswith(needle)]
        if len(prefix) == 1:
            return prefix[0]
        if len(prefix) > 1:
            return None
        substring = [element for element, label in labels if needle in label]
        if len(substring) == 1:
            return substring[0]
        return None

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _ensure_executor(self) -> Any:
        if self._executor is None:
            from core.action_executor import ActionExecutor
            from core.safety import SafetyGuard

            bus = self.bus
            self._executor = ActionExecutor(bus, self._history, SafetyGuard(bus))
            SERVICES.register("action_executor", self._executor)
        return self._executor

    def invoke_named(self, name: str) -> bool:
        element = self.resolve(name)
        if element is None:
            message = f"Control '{name}' was not found in the active window."
            self.bus.warning("App Controls", message)
            self.bus.publish("reader.say", {"text": message})
            return False
        label = getattr(element, "label", "")
        if getattr(element, "backend", "") == "ocr":
            # Recognised text has no InvokePattern; click the centre of its
            # rectangle through the same safety/dry-run/verification executor.
            left, top, width, height = getattr(element, "rect", (0, 0, 0, 0))
            result = self._ensure_executor().execute(
                "click", module=self.module_id,
                x=left + width / 2, y=top + height / 2,
                expect=label, description=f"Click text {label}",
            )
            return result.ok
        result = self._ensure_executor().execute(
            "invoke", module=self.module_id, element=element,
            expect=label, description=f"Activate {label}",
        )
        return result.ok

    def read_screen(self) -> str:
        labels = [item["label"] for item in self.element_dicts(12) if item["label"]]
        summary = "Active window controls: " + (", ".join(labels) if labels else "none found")
        self.bus.publish("reader.say", {"text": summary})
        self.emit("ui.screen", {"text": summary})
        return summary

    # ------------------------------------------------------------------
    # Bus handlers
    # ------------------------------------------------------------------
    def _on_tree_request(self, topic: str, payload: Any) -> None:
        self.refresh(background=True)

    def _on_invoke(self, topic: str, payload: Any) -> None:
        if isinstance(payload, dict):
            target = payload.get("name", payload.get("label", ""))
            element = payload.get("element")
        else:
            target, element = str(payload or ""), None
        if element is not None:
            self._ensure_executor().execute("invoke", module=self.module_id, element=element)
        else:
            self.invoke_named(str(target))

    def _on_command(self, topic: str, payload: Any) -> None:
        text = payload.get("text", "") if isinstance(payload, dict) else str(payload or "")
        match = re.search(r"\b(?:klikni|klik|click|aktiviraj|press)\s+(?P<target>.+)", str(text), re.IGNORECASE)
        if match:
            self.invoke_named(match.group("target"))

    def _on_read_screen(self, topic: str, payload: Any) -> None:
        self.read_screen()

    def _on_focus_change(self, topic: str, payload: Any) -> None:
        if self.effective_settings().get("auto_refresh_on_focus", True):
            self.refresh(background=True)

    def _on_safety(self, topic: str, payload: Any) -> None:
        self.emit("app_control.safety", payload)

    def shutdown(self) -> None:
        self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()

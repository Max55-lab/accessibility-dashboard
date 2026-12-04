"""ScreenReader -- native accessibility tree + TTS adapter."""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional

from core.module_base import ModuleBase

from .backends import (
    AccessibilityBackend,
    AccessibilityElement,
    BrailleOutput,
    QtFallbackBackend,
    create_backend,
    read_headings,
    read_table,
)
from .tts import SpeechEngine

DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "backend": "auto",  # auto | uia | atspi | ax | qt
    "tts_enabled": True,
    "rate": 170,
    "volume": 1.0,
    "read_focus_on_change": True,
    "read_hovered": True,
    "poll_ms": 700,
    "braille_enabled": False,
    "speech_delegate": "auto",  # auto | nvda | orca | off
    "nvda_dll": "",  # optional path to nvdaControllerClient.dll
    # JAWS/VoiceOver have no public speak API; let critical messages use local TTS.
    "critical_local_fallback": True,
}


class ScreenReader(ModuleBase):
    """Reads the focused / hovered UI element and speaks it aloud."""

    module_id = "reader"
    display_name = "Screen Reader"
    description = "Native UI accessibility (UIA/AT-SPI/AX) with TTS, focus announcement and hover read."
    CAPABILITIES = ("vision", "speech", "focus")

    def __init__(self, bus: Any, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(bus, config)
        self.backend: Optional[AccessibilityBackend] = None
        self.speech: Optional[SpeechEngine] = None
        self.external: Any = None
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_focus = ""
        self._last_hover = ""
        self._last_hover_time = 0.0
        self.braille = BrailleOutput(bus, bool(self.settings.get("braille_enabled", False)))
        self._unsubscribe = (
            bus.subscribe("reader.read_focused", self._on_read_request),
            bus.subscribe("reader.say", self._on_say_request),
            bus.subscribe("reader.read_hovered", self._on_hover_request),
            bus.subscribe("reader.read_headings", self._on_read_headings),
            bus.subscribe("reader.read_table", self._on_read_table),
            bus.subscribe("reader.braille", self._on_braille_request),
        )

    # ------------------------------------------------------------------
    # ModuleBase API
    # ------------------------------------------------------------------
    def default_settings(self) -> Dict[str, Any]:
        return dict(DEFAULTS)

    def start(self) -> None:
        cfg = self.effective_settings()
        requested = str(cfg.get("backend", "auto"))
        self.backend = create_backend(requested)
        if self.backend.name == "qt" and requested not in ("qt", "fallback"):
            # Native API missing/broken: keep working with the dashboard's own widgets.
            reason = getattr(self.backend, "fallback_reason", "")
            message = "Native accessibility backend unavailable; using Qt fallback."
            if reason:
                message += f" {reason}"
            else:
                message += " Install comtypes/pyatspi/pyobjc or enable OS accessibility permissions."
            self.bus.warning("Screen Reader", message)
        from core.external_speech import SpeechBridge

        self.external = SpeechBridge(
            self.bus,
            {
                "delegate": str(cfg.get("speech_delegate", "auto")),
                "nvda_dll": str(cfg.get("nvda_dll", "")),
                "critical_local_fallback": bool(cfg.get("critical_local_fallback", True)),
            },
        )
        self.speech = SpeechEngine(
            self.bus, int(cfg["rate"]), float(cfg["volume"]), external=self.external
        )
        self.speech.enabled = bool(cfg.get("tts_enabled"))
        self.emit("speech.status", self.external.status())
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._poll_loop, name="ScreenReader-Poll", daemon=True)
        self._thread.start()
        self.log.info("Screen reader started with backend %s", self.backend.name)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        if self.speech is not None:
            self.speech.shutdown()
            self.speech = None
        if self.external is not None:
            self.external.close()
            self.external = None
        self.backend = None

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)
        cfg = self.effective_settings()
        self.braille.enabled = bool(cfg.get("braille_enabled", False))
        if self.speech is not None:
            self.speech.configure(int(cfg["rate"]), float(cfg["volume"]))
            self.speech.enabled = bool(cfg.get("tts_enabled"))
        if self.external is not None:
            self.external.configure(
                {
                    "delegate": str(cfg.get("speech_delegate", "auto")),
                    "nvda_dll": str(cfg.get("nvda_dll", "")),
                    "critical_local_fallback": bool(cfg.get("critical_local_fallback", True)),
                }
            )
            self.emit("speech.status", self.external.status())
        self.emit("reader.settings", {"settings": cfg})

    # ------------------------------------------------------------------
    # Polling and event handlers
    # ------------------------------------------------------------------
    def _poll_loop(self) -> None:
        interval = max(0.1, float(self.effective_settings()["poll_ms"]) / 1000)
        while not self._stop_event.is_set():
            if self.effective_settings().get("read_focus_on_change") and self.backend is not None:
                try:
                    element = self.backend.describe_focused()
                    if element:
                        signature = f"{element.role}|{element.name}|{element.value}"
                        if signature != self._last_focus:
                            self._last_focus = signature
                            self._announce(element)
                except Exception as exc:
                    self.bus.warning("Screen Reader", f"Focus read failed: {exc}")
            self._stop_event.wait(interval)

    def _announce(self, element: AccessibilityElement) -> None:
        self.emit("reader.focus", element.to_dict())
        text = ", ".join(part for part in (element.role, element.name, element.value) if part)
        if self.speech is not None:
            self.speech.say(text)

    def read_focused(self) -> Optional[Dict[str, Any]]:
        """Called by the GUI's 'Read focused element' button."""

        if self.backend is None:
            return None
        element = self.backend.describe_focused()
        if element is None:
            return None
        self._announce(element)
        return element.to_dict()

    def read_hovered(self) -> Optional[Dict[str, Any]]:
        """Reads text under the mouse pointer (throttled internally)."""

        if self.backend is None or not self.effective_settings().get("read_hovered"):
            return None
        now = time.monotonic()
        if now - self._last_hover_time < 0.4:
            return None
        self._last_hover_time = now
        try:
            element = self.backend.describe_hovered()
        except Exception:
            return None
        if element is None:
            return None
        signature = f"{element.role}|{element.name}|{element.value}"
        if signature == self._last_hover:
            return None
        self._last_hover = signature
        self.emit("reader.hover", element.to_dict())
        text = ", ".join(part for part in (element.name, element.value) if part)
        if self.speech is not None:
            self.speech.say(text)
        return element.to_dict()

    def elements(self) -> list[AccessibilityElement]:
        return self.backend.elements() if self.backend is not None else []

    def highlight(self, element: AccessibilityElement) -> None:
        if self.backend is not None:
            self.backend.highlight(element)

    def say(self, text: str, critical: bool = False) -> None:
        if self.speech is not None:
            self.speech.say(text, critical=critical)

    def cancel_speech(self) -> None:
        """Panic key: silence both local and delegated speech."""

        if self.speech is not None:
            self.speech.cancel()
        elif self.external is not None:
            self.external.cancel()

    def speech_status(self) -> Dict[str, Any]:
        """Which voice currently owns announcements (shown in the panel)."""

        if self.external is not None:
            return self.external.status()
        return {"delegate": "off", "backend": "stopped", "external": False}

    def health(self) -> Dict[str, Any]:
        """Lifecycle + a capability probe (ready vs setup/permission required)."""

        base = super().health()
        backend_name = self.backend.name if self.backend is not None else "none"
        available, message = (False, "No backend.")
        if self.backend is not None:
            try:
                available, message = self.backend.availability()
            except Exception as exc:  # probing must never crash the panel
                available, message = False, f"Capability probe failed: {exc}"
        base.update(
            {
                "backend": backend_name,
                "available": available,
                "availability_message": message,
                "fallback_reason": getattr(self.backend, "fallback_reason", ""),
                "speech": self.speech_status(),
            }
        )
        return base

    # Bus-driven requests let other modules (e.g. Switch Access) speak without
    # importing the ScreenReader class.
    def _on_read_request(self, topic: str, payload: Any) -> None:
        if self.is_running:
            self.read_focused()

    def _on_say_request(self, topic: str, payload: Any) -> None:
        text = payload.get("text", "") if isinstance(payload, dict) else str(payload or "")
        critical = bool(payload.get("critical", False)) if isinstance(payload, dict) else False
        self.say(text, critical=critical)

    def _on_hover_request(self, topic: str, payload: Any) -> None:
        if self.is_running:
            self.read_hovered()

    def announce_headings(self) -> List[str]:
        lines = read_headings(self.elements())
        text = "; ".join(lines) if lines else "No headings found."
        self.emit("reader.semantic", {"kind": "headings", "lines": lines})
        self.say(text)
        return lines

    def announce_table(self, name: str = "") -> List[str]:
        lines = read_table(self.elements(), name)
        text = ". ".join(lines) if lines else "No table cells found."
        self.emit("reader.semantic", {"kind": "table", "lines": lines})
        self.say(text)
        return lines

    def display_braille(self, text: str = "") -> bool:
        if not text:
            element = self.backend.describe_focused() if self.backend is not None else None
            text = element.label if element is not None else ""
        return self.braille.display(text)

    def _on_read_headings(self, topic: str, payload: Any) -> None:
        if self.is_running:
            self.announce_headings()

    def _on_read_table(self, topic: str, payload: Any) -> None:
        if self.is_running:
            name = payload.get("name", "") if isinstance(payload, dict) else str(payload or "")
            self.announce_table(name)

    def _on_braille_request(self, topic: str, payload: Any) -> None:
        text = payload.get("text", "") if isinstance(payload, dict) else str(payload or "")
        self.display_braille(text)

    def shutdown(self) -> None:
        self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()

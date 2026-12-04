"""SwitchAccess -- single-switch scanning for users with limited motor control.

The adapter is intentionally independent of Eye/voice/reader modules.  It
publishes ``switch.highlight`` / ``switch.select`` events and can activate any
accessibility target supplied by a backend or injected by the GUI.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Optional

from core.errors import AccessibilityError
from core.module_base import ModuleBase
from core.services import SERVICES

DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "scan_interval_ms": 900,
    "switch_key": "space",
    "wrap": True,
    "speak_labels": True,
    "pause_on_select": False,
    "max_targets": 60,
    # key | head_nod | sip_puff | foot_pedal | gamepad
    "switch_source": "key",
    # Use a second input channel to confirm a risky voice command.
    "cross_modal_confirm": True,
}


class SwitchAccess(ModuleBase):
    """Linear scanner driven by one key/switch."""

    module_id = "switch"
    display_name = "Switch Access"
    description = "Scans UI targets in sequence; one switch press or spacebar selects."
    CAPABILITIES = ("motor", "scanning", "keyboard")

    def __init__(self, bus: Any, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(bus, config)
        self._targets: List[Dict[str, Any]] = []
        self._index = 0
        self._paused = False
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._listener: Any = None
        self._lock = threading.RLock()
        self._target_provider: Optional[Callable[[], List[Dict[str, Any]]]] = None
        self._nod_state = ""
        self._last_nod = 0.0
        self._unsubscribe = (
            bus.subscribe("eye.gaze", self._on_gaze),
            bus.subscribe("safety.cross_modal_required", self._on_cross_modal_required),
            bus.subscribe("gamepad.button", lambda topic, payload: self.select()),
        )

    # ------------------------------------------------------------------
    # ModuleBase API
    # ------------------------------------------------------------------
    def default_settings(self) -> Dict[str, Any]:
        return dict(DEFAULTS)

    def start(self) -> None:
        cfg = self.effective_settings()
        if self._target_provider is None:
            # Prefer the shared, progressively-disclosed App Controls target
            # list when that module is loaded; otherwise fall back to a raw
            # accessibility scan (still application-agnostic).
            app_control = SERVICES.get("app_control")
            if app_control is not None and hasattr(app_control, "switch_targets"):
                self._target_provider = app_control.switch_targets
        if not self._targets:
            self.refresh_targets()
        if not self._targets:
            raise AccessibilityError(
                "No scannable targets found. Open a window with buttons, or add targets "
                "from the Switch Access panel."
            )
        self._stop_event.clear()
        self._paused = False
        self._index = 0
        self._start_switch_listener(str(cfg["switch_key"]))
        self._thread = threading.Thread(target=self._scan_loop, name="SwitchAccess-Scanner", daemon=True)
        self._thread.start()
        self._publish_highlight()
        self.log.info(
            "Switch access scanning started (%s targets, source=%s)",
            len(self._targets),
            cfg.get("switch_source", "key"),
        )

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:  # pragma: no cover
                pass
            self._listener = None
        self.emit("switch.highlight", {"index": -1, "count": len(self._targets), "label": ""})

    def configure(self, settings: Dict[str, Any]) -> None:
        key_changed = "switch_key" in settings and settings["switch_key"] != self.settings.get("switch_key")
        self.settings.update(settings)
        if key_changed and self.is_running:
            self._start_switch_listener(str(self.effective_settings()["switch_key"]))
        self.emit("switch.settings", {"settings": self.effective_settings()})

    # ------------------------------------------------------------------
    # Target management
    # ------------------------------------------------------------------
    def set_target_provider(self, provider: Callable[[], List[Dict[str, Any]]]) -> None:
        """The GUI can supply its own ordered widget list instead of the OS tree."""

        self._target_provider = provider

    def set_targets(self, targets: List[Dict[str, Any]]) -> None:
        with self._lock:
            self._targets = list(targets)[: int(self.effective_settings()["max_targets"])]
            self._index = 0

    def refresh_targets(self) -> List[Dict[str, Any]]:
        """Collect targets from the injected provider or the accessibility backend."""

        targets: List[Dict[str, Any]] = []
        if self._target_provider is not None:
            try:
                targets = [
                    t if isinstance(t, dict) else {"label": str(t), "element": None}
                    for t in self._target_provider()
                ]
            except Exception as exc:
                self.bus.warning("Switch Access", f"Target provider failed: {exc}")
        if not targets:
            targets = self._targets_from_backend()
        self.set_targets(targets)
        self.emit("switch.targets", {"count": len(self._targets)})
        return list(self._targets)

    def _targets_from_backend(self) -> List[Dict[str, Any]]:
        try:
            from modules.screen_reader.backends import create_backend

            backend = create_backend("auto")
            elements = backend.elements()
            # Keep the originating backend with each target so activation uses
            # the same OS API that discovered it (Qt fallback -> Qt click,
            # UIA -> InvokePattern, AT-SPI -> doAction, AX -> Press).
            return [
                {"label": e.label, "element": e, "backend": backend}
                for e in elements
            ]
        except Exception as exc:
            self.bus.warning("Switch Access", f"Accessibility target scan failed: {exc}")
            return []

    # ------------------------------------------------------------------
    # Scanning state machine
    # ------------------------------------------------------------------
    def _scan_loop(self) -> None:
        interval = max(0.1, float(self.effective_settings()["scan_interval_ms"]) / 1000)
        while not self._stop_event.is_set():
            if not self._paused:
                self._publish_highlight()
                self._stop_event.wait(interval)
                if self._paused:
                    continue
                with self._lock:
                    if self._index + 1 >= len(self._targets):
                        self._index = 0 if self.effective_settings().get("wrap") else len(self._targets) - 1
                    else:
                        self._index += 1
            else:
                self._stop_event.wait(0.1)

    def _current(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._targets or not 0 <= self._index < len(self._targets):
                return None
            return self._targets[self._index]

    def _publish_highlight(self) -> None:
        target = self._current()
        if target is None:
            return
        with self._lock:
            index, count = self._index, len(self._targets)
        element = target.get("element")
        payload = {
            "index": index,
            "count": count,
            "label": str(target.get("label", "")),
            "rect": list(element.rect) if element is not None and hasattr(element, "rect") else None,
        }
        self.emit("switch.highlight", payload)
        if self.effective_settings().get("speak_labels"):
            self.emit("reader.say", {"text": payload["label"]})

    def next(self) -> None:
        with self._lock:
            if self._targets:
                self._index = (self._index + 1) % len(self._targets)
        self._publish_highlight()

    def previous(self) -> None:
        with self._lock:
            if self._targets:
                self._index = (self._index - 1) % len(self._targets)
        self._publish_highlight()

    def pause(self, paused: Optional[bool] = None) -> bool:
        self._paused = not self._paused if paused is None else bool(paused)
        self.emit("switch.pause", {"paused": self._paused})
        return self._paused

    def select(self) -> None:
        """Activate the highlighted target (called by the switch or GUI).

        System-level activation is routed through the **one shared
        ActionExecutor** (``SafetyGuard`` + dry-run + verification + undo +
        history + audit).  Nothing is activated while input is emergency-
        locked, and we never call a raw backend/``handle.click()`` to bypass
        those guarantees (this adapter's own ADR rule 3).
        """

        target = self._current()
        if target is None:
            return
        label = str(target.get("label", ""))
        payload = {"index": target.get("index", 0), "label": label}
        self.emit("switch.select", payload)
        self._confirm_pending()

        guard = SERVICES.get("safety_guard")
        executor = SERVICES.get("action_executor")
        try:
            if guard is not None and getattr(guard, "locked", False):
                message = "Input is locked (emergency stop); activation blocked."
                self.bus.warning("Switch Access", message)
                self.bus.publish("reader.say", {"text": message, "critical": True})
                if self.effective_settings().get("pause_on_select"):
                    self.pause(True)
                return

            element = target.get("element")
            if element is not None and executor is not None:
                executor.execute(
                    "invoke",
                    module=self.module_id,
                    element=element,
                    expect=label,
                    description=f"Switch select {label}".strip(),
                )
            elif element is not None:
                # No shared executor registered: do NOT bypass safety.
                self.bus.warning(
                    "Switch Access",
                    "ActionExecutor unavailable; activation skipped for safety.",
                )
            else:
                # GUI-supplied pure callbacks aren't system-level input
                # injection, but they are still gated by safety and the lock.
                callback = target.get("callback")
                handle = target.get("handle")
                allowed = guard is None or guard.allow(f"Switch select {label}".strip())
                if allowed and callable(callback):
                    callback()
                if allowed and handle is not None and hasattr(handle, "click"):
                    handle.click()
        except Exception as exc:
            self.bus.warning("Switch Access", f"Could not activate target: {exc}")
        if self.effective_settings().get("pause_on_select"):
            self.pause(True)

    def _confirm_pending(self) -> None:
        """A switch press can be the second channel for a risky voice action."""

        if not self.effective_settings().get("cross_modal_confirm", True):
            return
        from core.services import SERVICES

        guard = SERVICES.get("safety_guard")
        description = getattr(guard, "pending", None) if guard is not None else None
        if description:
            self.bus.publish("safety.cross_modal", {"description": description, "source": "switch"})

    def _on_cross_modal_required(self, topic: str, payload: Any) -> None:
        description = payload.get("description", "") if isinstance(payload, dict) else str(payload or "")
        self.bus.publish("reader.say", {"text": f"Press the switch to confirm: {description}."})

    def _on_gaze(self, topic: str, payload: Any) -> None:
        """Head-nod / head-switch source derived from the eye camera.

        A downward-then-upward head movement (approximated by the gaze direction
        reported by the eye tracker) acts as a switch press.  This needs no extra
        hardware and is deliberately debounced.
        """

        if self.effective_settings().get("switch_source") != "head_nod" or not self.is_running:
            return
        direction = str(payload.get("direction", "")) if isinstance(payload, dict) else ""
        now = time.monotonic()
        if direction == "down" and self._nod_state != "down":
            self._nod_state = "down"
            self._last_nod = now
        elif direction == "up" and self._nod_state == "down" and now - self._last_nod < 1.5:
            self._nod_state = ""
            self._last_nod = now
            self.select()

    # ------------------------------------------------------------------
    # Switch input
    # ------------------------------------------------------------------
    def _start_switch_listener(self, key_name: str) -> None:
        source = str(self.effective_settings().get("switch_source", "key"))
        if source == "head_nod":
            self.bus.publish("reader.say", {"text": "Head nod switch enabled; use the eye camera."})
            return
        if source == "gamepad":
            if self._start_gamepad_listener():
                return
            self.bus.warning(
                "Switch Access",
                "Gamepad unavailable (install pygame); using the configured key instead.",
            )
        elif source == "sip_puff":
            key_name = "f12"  # remap a sip-and-puff device to this key in its software
        elif source == "foot_pedal":
            key_name = "f11"
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:  # pragma: no cover
                pass
            self._listener = None
        try:
            from pynput import keyboard

            special = {
                "space": keyboard.Key.space,
                "enter": keyboard.Key.enter,
                "ctrl": keyboard.Key.ctrl,
                "alt": keyboard.Key.alt,
                "shift": keyboard.Key.shift,
                "tab": keyboard.Key.tab,
            }
            expected = special.get(key_name.lower(), key_name.lower())

            def on_press(key: Any) -> bool | None:
                matches = key == expected
                if not matches and hasattr(key, "char") and key.char:
                    matches = key.char.lower() == expected
                if matches:
                    self.select()
                    return False  # consume the switch press
                return None

            self._listener = keyboard.Listener(on_press=on_press)
            self._listener.start()
        except Exception as exc:
            self.bus.warning(
                "Switch Access",
                f"Switch key listener unavailable ({exc}); use the Select button in the GUI.",
            )

    def _start_gamepad_listener(self) -> bool:
        """Optional gamepad/button adapter via pygame (dependency is optional)."""

        try:
            import pygame  # type: ignore
        except Exception:
            return False
        try:
            pygame.init()
            if pygame.joystick.get_count() == 0:
                return False
            joystick = pygame.joystick.Joystick(0)
            joystick.init()
            stop_event = threading.Event()

            def poll() -> None:
                pressed = False
                while not stop_event.wait(0.05):
                    pygame.event.pump()
                    down = bool(joystick.get_button(0))
                    if down and not pressed:
                        self.select()
                    pressed = down

            thread = threading.Thread(target=poll, name="SwitchAccess-Gamepad", daemon=True)
            thread.start()

            class _Stopper:
                def stop(self) -> None:
                    stop_event.set()

            self._listener = _Stopper()
            return True
        except Exception as exc:
            self.bus.warning("Switch Access", f"Gamepad listener failed: {exc}")
            return False

    def shutdown(self) -> None:
        self.stop()
        for unsubscribe in self._unsubscribe:
            unsubscribe()

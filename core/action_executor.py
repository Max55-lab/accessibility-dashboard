"""One execution point for every action aimed at another application.

Modules never call ``pynput`` or a native accessibility backend directly for
"real" actions.  They call this executor, which adds the four things the
professor asked for:

* a single, application-agnostic API (invoke / type / click / scroll / hotkey),
* a safety gate (confirm destructive actions, respect the emergency lock),
* a dry-run switch,
* verification and shared undo/redo history.

Because every action goes through one place, a future backend change (for
example replacing pynput with OS-level SendInput) touches one file, not four
adapters.
"""

from __future__ import annotations

import platform
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

from core.action_history import ActionHistory
from core.event_bus import EventBus
from core.input_arbitrator import InputArbitrator
from core.safety import SafetyGuard

SUPPORTED_ACTIONS: tuple[str, ...] = (
    "invoke",       # activate an AccessibilityElement via UIA/AX/AT-SPI
    "type",         # type text into the focused control
    "click",        # left click at the current pointer (or given x/y)
    "right_click",
    "double_click",
    "scroll",       # {"amount": +/-1}
    "hotkey",       # {"combo": "ctrl+b"}
    "key",          # {"key": "enter"}
    "launch",       # published as app.launch; handled by app_bridge
    "focus",        # published as app.focus; handled by app_bridge
    "rescan",       # published as app.rescan
    "confirm",
    "cancel",
)


@dataclass
class ActionResult:
    """Normalised outcome, also published on the bus."""

    ok: bool
    description: str
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": self.ok, "description": self.description, "detail": self.detail}


class ActionExecutor:
    """Executes actions against the active window and records them."""

    def __init__(
        self,
        bus: EventBus,
        history: Optional[ActionHistory] = None,
        guard: Optional[SafetyGuard] = None,
        settings: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.bus = bus
        self.history = history or ActionHistory(bus)
        self.guard = guard or SafetyGuard(bus)
        self.settings: Dict[str, Any] = dict(settings or {})
        self.arbitrator = InputArbitrator(
            bus, float(self.settings.get("input_cooldown_ms", 250.0))
        )
        self._last_result: Optional[ActionResult] = None
        # Any module may request an action without importing this class.
        self._unsubscribe = bus.subscribe("action.execute", self._on_execute_request)

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    @property
    def dry_run(self) -> bool:
        return bool(self.settings.get("dry_run", False))

    @property
    def verify_enabled(self) -> bool:
        return bool(self.settings.get("verify_actions", True))

    def configure(self, settings: Dict[str, Any]) -> None:
        self.settings.update(settings)
        if "input_cooldown_ms" in settings:
            self.arbitrator.configure(float(settings["input_cooldown_ms"]))
        self.guard.configure(
            {"confirm_destructive": self.settings.get("confirm_destructive", True)}
        )

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------
    def execute(self, kind: str, module: str = "system", **kwargs: Any) -> ActionResult:
        """Execute one action and publish ``action.executed`` / ``action.failed``."""

        kind = (kind or "").lower()
        description = str(kwargs.get("description") or self._describe(kind, kwargs))
        before_state = ""
        if kind not in SUPPORTED_ACTIONS:
            result = ActionResult(False, description, f"Unsupported action: {kind}")
        elif not self.guard.allow(
            description,
            retry=lambda: self.execute(kind, module=module, **kwargs),
        ):
            # A pending confirmation publishes "safety.confirm" and returns False.
            # On "safety.confirmed" the guard re-runs this exact action.
            result = ActionResult(False, description, "Waiting for confirmation or input is locked.")
        elif not self.arbitrator.allow(module, kind):
            result = ActionResult(False, description, "Suppressed by input arbitration")
        elif self.dry_run:
            result = ActionResult(True, description, "Dry run -- nothing was executed.")
            self.bus.publish("reader.say", {"text": f"Dry run: {description}"})
        else:
            # Snapshot the focused control so a click/invoke can be undone by
            # returning focus, and so verification can require a real change.
            before_state = ""
            if self.verify_enabled and kwargs.get("verify", True) and kind in ("invoke", "type", "click"):
                before_state = self._focus_state()
            if kind in ("click", "double_click", "right_click", "invoke") and "undo_element" not in kwargs:
                try:
                    from modules.screen_reader.backends import create_backend

                    kwargs["undo_element"] = create_backend("auto").describe_focused()
                except Exception:  # focus snapshot is best-effort
                    kwargs["undo_element"] = None
            handler: Callable[..., ActionResult] = getattr(self, f"_do_{kind}")
            try:
                result = handler(**kwargs)
            except Exception as exc:  # every backend can fail; never crash a module
                self.bus.error("ActionExecutor", f"{description} failed: {exc}", exc)
                result = ActionResult(False, description, str(exc))

        self._last_result = result
        # Publish only JSON-friendly parameters: a UI element handle must never
        # enter the audit log or a saved task recording.
        safe_params = {
            key: value
            for key, value in kwargs.items()
            if key not in ("element", "undo_element", "verify", "description")
            and isinstance(value, (str, int, float, bool, type(None)))
        }
        self.bus.publish(
            "action.executed" if result.ok else "action.failed",
            {"action": kind, "module": module, "params": safe_params, **result.to_dict()},
        )
        if result.ok and kind not in ("confirm", "cancel", "rescan"):
            self._record(kind, description, module, kwargs)
        if (
            result.ok
            and self.verify_enabled
            and bool(kwargs.get("verify", True))
            and kind in ("invoke", "type", "click")
        ):
            self.verify(expected=str(kwargs.get("expect", "")), before=before_state)
        return result

    # ------------------------------------------------------------------
    # Concrete actions
    # ------------------------------------------------------------------
    def _do_invoke(self, element: Any = None, **_: Any) -> ActionResult:
        if element is None:
            return ActionResult(False, "Activate control", "No element supplied")
        backend = getattr(element, "backend", "")
        if backend:
            from modules.screen_reader.backends import create_backend

            create_backend(backend).activate(element)
        elif hasattr(element, "handle") and element.handle is not None:
            try:
                element.handle.SetFocus()
            except Exception:
                pass
        else:
            return ActionResult(False, "Activate control", "Element has no activation backend")
        return ActionResult(True, getattr(element, "label", "Activate control"))

    def _do_type(self, text: str = "", **_: Any) -> ActionResult:
        from pynput import keyboard

        keyboard.write(str(text))
        return ActionResult(True, f"Type: {text[:60]}")

    def _do_click(self, x: Optional[float] = None, y: Optional[float] = None, **_: Any) -> ActionResult:
        from pynput import mouse

        controller = mouse.Controller()
        if x is not None and y is not None:
            controller.position = (float(x), float(y))
        controller.click(controller.Button.left)
        return ActionResult(True, "Left click")

    def _do_right_click(self, **_: Any) -> ActionResult:
        from pynput import mouse

        controller = mouse.Controller()
        controller.click(controller.Button.right)
        return ActionResult(True, "Right click")

    def _do_double_click(self, **_: Any) -> ActionResult:
        from pynput import mouse

        controller = mouse.Controller()
        controller.click(controller.Button.left, 2)
        return ActionResult(True, "Double click")

    def _do_scroll(self, amount: int = 1, **_: Any) -> ActionResult:
        from pynput import mouse

        # Kept consistent with the original voice action: positive = up,
        # negative = down.  pynput leaves the physical direction platform-
        # specific, so one sign convention here matters more than the label.
        value = 1 if int(amount) >= 0 else -1
        mouse.Controller().scroll(0, value)
        return ActionResult(True, "Scroll up" if value > 0 else "Scroll down")

    def _do_hotkey(self, combo: str = "", **_: Any) -> ActionResult:
        from core.hotkey_manager import normalize_hotkey
        from pynput import keyboard

        keys = normalize_hotkey(combo)
        mapping = {"ctrl": keyboard.Key.ctrl, "alt": keyboard.Key.alt,
                   "shift": keyboard.Key.shift, "cmd": keyboard.Key.cmd}
        modifiers = [mapping[name] for name in keys if name in mapping]
        others = [name for name in keys if name not in mapping]
        with keyboard.Controller().pressed(*modifiers):
            for key in others:
                keyboard.Controller().tap(key)
        return ActionResult(True, f"Hotkey: {combo}")

    def _do_key(self, key: str = "enter", **_: Any) -> ActionResult:
        from pynput import keyboard

        special = {"enter": keyboard.Key.enter, "tab": keyboard.Key.tab, "esc": keyboard.Key.esc,
                   "space": keyboard.Key.space, "backspace": keyboard.Key.backspace,
                   "delete": keyboard.Key.delete, "up": keyboard.Key.up, "down": keyboard.Key.down}
        keyboard.Controller().tap(special.get(key.lower(), key))
        return ActionResult(True, f"Key: {key}")

    def _do_launch(self, target: str = "", app: Any = None, **_: Any) -> ActionResult:
        # app_bridge owns the OS-specific launch code; the executor only routes.
        self.bus.publish("app.launch", {"target": target, "app": app})
        return ActionResult(True, f"Launch request: {target}", "Handled by app_bridge")

    def _do_focus(self, target: str = "", **_: Any) -> ActionResult:
        self.bus.publish("app.focus", {"target": target})
        return ActionResult(True, f"Focus request: {target}", "Handled by app_bridge")

    def _do_rescan(self, **_: Any) -> ActionResult:
        self.bus.publish("app.rescan", {})
        return ActionResult(True, "Rescan applications")

    def _do_confirm(self, **_: Any) -> ActionResult:
        self.bus.publish("safety.confirmed", {})
        return ActionResult(True, "Confirmed")

    def _do_cancel(self, **_: Any) -> ActionResult:
        self.bus.publish("safety.cancelled", {})
        return ActionResult(True, "Cancelled")

    # ------------------------------------------------------------------
    # Verification and history
    # ------------------------------------------------------------------
    @staticmethod
    def _element_state(element: Any) -> str:
        """Label + value of a control, used to prove an action changed something."""

        return f"{getattr(element, 'label', '')}|{getattr(element, 'value', '')}".casefold()

    def _focus_state(self) -> str:
        try:
            from modules.screen_reader.backends import create_backend

            element = create_backend("auto").describe_focused()
            return self._element_state(element) if element is not None else ""
        except Exception:
            return ""

    def verify(self, expected: str = "", before: str = "") -> ActionResult:
        """Re-read the focused element and require evidence when possible.

        ``expected`` is a substring the new focus must contain.  ``before`` is
        the state captured just before the action: when the native tree is
        available and nothing changed, verification now reports failure instead
        of blindly claiming success.  When no accessibility API exists (e.g. an
        offscreen test) verification stays best-effort and says so explicitly.
        """

        detail = ""
        ok = True
        try:
            from modules.screen_reader.backends import create_backend

            element = create_backend("auto").describe_focused()
            if element is not None:
                detail = element.label
                current = self._element_state(element)
                if expected and expected.casefold() not in detail.casefold():
                    ok, detail = False, f"Expected '{expected}', found '{detail}'"
                elif before and before == current and not expected:
                    ok, detail = False, "No observable change after action"
            else:
                detail = "No native focus information available"
                if expected:
                    ok, detail = False, f"Cannot verify '{expected}': {detail}"
        except Exception as exc:  # verification is best-effort, not fatal
            ok, detail = False, f"Verification unavailable: {exc}"
        result = ActionResult(ok, "Verify action", detail)
        self.bus.publish("action.verified", result.to_dict())
        if detail:
            self.bus.publish("reader.say", {"text": detail})
        return result

    def _record(self, kind: str, description: str, module: str, kwargs: Dict[str, Any]) -> None:
        undo: Optional[Callable[[], None]] = None
        if kind == "type" and kwargs.get("text"):
            undo = lambda text=str(kwargs["text"]): self._undo_typing(text)
        elif kind == "scroll" and "amount" in kwargs:
            undo = lambda amount=int(kwargs["amount"]): self.execute("scroll", module="history", amount=-amount)
        elif kwargs.get("undo_element") is not None:
            # Best-effort: restore focus to the control that was active before
            # a click/invoke.  It cannot undo data changes, but it does undo the
            # navigation that most often follows an accidental activation.
            element = kwargs["undo_element"]
            undo = lambda element=element: self._do_invoke(element=element)
        self.history.push(description, module=module, kind=kind, undo=undo, action=kind)

    @staticmethod
    def _undo_typing(text: str) -> None:
        """Best-effort undo: one Ctrl/Cmd+Z per whitespace-delimited chunk."""

        from pynput import keyboard

        modifier = keyboard.Key.cmd if platform.system() == "Darwin" else keyboard.Key.ctrl
        chunks = max(1, len(text.split()))
        controller = keyboard.Controller()
        for _ in range(chunks):
            with controller.pressed(modifier):
                controller.tap("z")

    # ------------------------------------------------------------------
    def _on_execute_request(self, topic: str, payload: Any) -> None:
        """Bus entry point used by Voice/Eye/Switch (no direct imports)."""

        if not isinstance(payload, dict):
            return
        kind = str(payload.get("kind", ""))
        kwargs = dict(payload.get("kwargs", {}) or {})
        module = str(kwargs.pop("module", payload.get("module", "bus")))
        if "description" in payload and "description" not in kwargs:
            kwargs["description"] = payload["description"]
        self.execute(kind, module=module, **kwargs)

    def shutdown(self) -> None:
        self._unsubscribe()

    @staticmethod
    def _describe(kind: str, kwargs: Dict[str, Any]) -> str:
        words = {
            "invoke": "Activate control",
            "type": f"Type {str(kwargs.get('text', ''))[:40]}",
            "click": "Click",
            "right_click": "Right click",
            "double_click": "Double click",
            "scroll": "Scroll",
            "hotkey": f"Hotkey {kwargs.get('combo', '')}",
            "key": f"Press {kwargs.get('key', '')}",
            "launch": f"Open {kwargs.get('target', '')}",
            "focus": f"Switch to {kwargs.get('target', '')}",
            "rescan": "Refresh application list",
            "confirm": "Confirm action",
            "cancel": "Cancel action",
        }
        return words.get(kind, kind)

    @property
    def last_result(self) -> Optional[ActionResult]:
        return self._last_result

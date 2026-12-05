"""Global hotkeys via ``pynput`` with graceful degradation.

Hotkey strings use a simple, cross-platform syntax::

    "alt+v"          -> Alt + V
    "ctrl+shift+e"   -> Ctrl + Shift + E
    "space"          -> Space (useful for switch access)
    "cmd+k"          -> Cmd on macOS, Win on Windows

When pynput cannot install a global listener (missing X11/Wayland portal or
macOS accessibility permission) the manager reports a warning; in-app
QShortcuts in the GUI still work, so the dashboard remains usable.
"""

from __future__ import annotations

import logging
import platform
import threading
from typing import Any, Callable, Dict, FrozenSet, Optional

from core.event_bus import EventBus

logger = logging.getLogger(__name__)

_SYSTEM = platform.system()

_MODIFIER_ALIASES = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "option": "alt",
    "shift": "shift",
    "cmd": "cmd",
    "command": "cmd",
    "super": "cmd",
    "win": "cmd",
    "meta": "cmd",
}

_SPECIAL_KEYS = {
    " ": "space",
    "space": "space",
    "enter": "enter",
    "return": "enter",
    "esc": "esc",
    "escape": "esc",
    "tab": "tab",
    "backspace": "backspace",
    "delete": "delete",
    "up": "up",
    "down": "down",
    "left": "left",
    "right": "right",
    "home": "home",
    "end": "end",
    "pageup": "pageup",
    "pagedown": "pagedown",
}


def normalize_hotkey(spec: str) -> FrozenSet[str]:
    """Parse a hotkey string into a normalised set of key names.

    Raises ``ValueError`` with a user-readable explanation for empty or
    modifier-only combinations (a bare modifier would fire constantly).
    """

    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("Hotkey cannot be empty")
    parts = [p.strip().lower() for p in spec.replace("+", " ").split() if p.strip()]
    if not parts:
        raise ValueError("Hotkey cannot be empty")
    keys: set[str] = set()
    for part in parts:
        clean = part.strip("<>")
        keys.add(_MODIFIER_ALIASES.get(clean, _SPECIAL_KEYS.get(clean, clean)))
    if keys.issubset({"ctrl", "alt", "shift", "cmd"}):
        raise ValueError("Add a normal key (for example 'v') to the hotkey")
    return frozenset(keys)


class HotkeyManager:
    """Installs a pynput listener and publishes matched hotkeys on the bus."""

    TOPIC = "hotkey.pressed"

    def __init__(self, bus: EventBus, bindings: Optional[Dict[str, str]] = None) -> None:
        self.bus = bus
        self.bindings: Dict[str, FrozenSet[str]] = {}
        self.rebind(bindings or {})
        self._listener: Any = None
        self._pressed: set[str] = set()
        self._lock = threading.RLock()
        self.available = False

    # ------------------------------------------------------------------
    def rebind(self, bindings: Dict[str, str]) -> None:
        """Replace hotkey bindings.  Invalid entries are skipped with a warning."""

        parsed: Dict[str, FrozenSet[str]] = {}
        for action, spec in bindings.items():
            if not spec:
                continue
            try:
                parsed[action] = normalize_hotkey(spec)
            except ValueError as exc:
                self.bus.warning("Hotkeys", f"{action}: {exc}")
        self.bindings = parsed

    # ------------------------------------------------------------------
    def conflicts(self) -> list[tuple[str, str]]:
        """Return pairs of actions that resolved to the same key combination."""

        seen: Dict[FrozenSet[str], str] = {}
        duplicates: list[tuple[str, str]] = []
        for action, combo in self.bindings.items():
            if combo in seen:
                duplicates.append((action, seen[combo]))
            else:
                seen[combo] = action
        return duplicates

    def validate(self) -> list[str]:
        """Human-readable problems with the current bindings."""

        return [f"'{action}' duplicates '{other}'" for action, other in self.conflicts()]

    # ------------------------------------------------------------------
    def start(self) -> None:
        if self._listener is not None:
            return
        try:
            from pynput import keyboard
        except Exception as exc:
            self.bus.warning("Hotkeys", f"Global hotkeys are unavailable (pynput: {exc})")
            return

        self._keyboard = keyboard

        def on_press(key: Any) -> None:
            self._dispatch(self._key_name(key))

        def on_release(key: Any) -> None:
            name = self._key_name(key)
            if name:
                with self._lock:
                    self._pressed.discard(name)

        try:
            self._listener = keyboard.Listener(on_press=on_press, on_release=on_release)
            self._listener.start()
            self.available = True
            logger.info("Global hotkey listener started (%s)", _SYSTEM)
        except Exception as exc:
            self._listener = None
            self.bus.warning(
                "Hotkeys",
                "Could not install a global key listener; check OS accessibility permissions "
                f"({exc})",
            )

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:  # pragma: no cover
                pass
            self._listener = None
        self.available = False

    # ------------------------------------------------------------------
    def _dispatch(self, name: Optional[str]) -> Optional[str]:
        """Publish a matched action once per physical key press.

        ``on_press`` keeps firing while a key is held (OS key repeat).  Ignoring
        a name that is already down prevents a held ``alt+shift+x`` from
        repeatedly triggering emergency stop.
        """

        if name is None:
            return None
        with self._lock:
            if name in self._pressed:
                return None  # key-repeat, not a new press
            self._pressed.add(name)
            snapshot = set(self._pressed)
        for action, combo in self.bindings.items():
            if combo.issubset(snapshot) and name in combo:
                self.bus.publish(self.TOPIC, {"action": action, "hotkey": combo})
                return action
        return None

    def _key_name(self, key: Any) -> Optional[str]:
        """Map pynput key objects to our canonical names."""

        try:
            special = getattr(self, "_keyboard", None)
            if special is None:
                return None
            if isinstance(key, special.Key):
                mapping = {
                    special.Key.ctrl: "ctrl",
                    special.Key.ctrl_l: "ctrl",
                    special.Key.ctrl_r: "ctrl",
                    special.Key.alt: "alt",
                    special.Key.alt_l: "alt",
                    special.Key.alt_gr: "alt",
                    special.Key.alt_r: "alt",
                    special.Key.shift: "shift",
                    special.Key.shift_l: "shift",
                    special.Key.shift_r: "shift",
                    special.Key.cmd: "cmd",
                    special.Key.cmd_l: "cmd",
                    special.Key.cmd_r: "cmd",
                    special.Key.space: "space",
                    special.Key.enter: "enter",
                    special.Key.esc: "esc",
                    special.Key.tab: "tab",
                    special.Key.backspace: "backspace",
                    special.Key.delete: "delete",
                    special.Key.up: "up",
                    special.Key.down: "down",
                    special.Key.left: "left",
                    special.Key.right: "right",
                    special.Key.home: "home",
                    special.Key.end: "end",
                    special.Key.page_up: "pageup",
                    special.Key.page_down: "pagedown",
                }
                return mapping.get(key)
            char = getattr(key, "char", None)
            return char.lower() if char else None
        except Exception:  # pragma: no cover
            return None

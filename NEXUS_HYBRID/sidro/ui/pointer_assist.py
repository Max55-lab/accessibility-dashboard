from __future__ import annotations

from typing import Optional, Tuple

from PyQt6.QtCore import QObject, pyqtSignal


class PointerAssist(QObject):
    """Thin Qt wrapper around pynput: pointer tracking + synthetic clicks.

    The listener runs on its own thread and only emits Qt signals, so all UI
    work happens on the GUI thread.
    """

    moved = pyqtSignal(int, int)
    mouse_clicked = pyqtSignal(int, int)
    error = pyqtSignal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._listener = None
        self._controller = None
        self.dry_run = False

    @property
    def running(self) -> bool:
        return self._listener is not None

    def _dry(self, what: str) -> Tuple[bool, str]:
        return True, f"Dry run: nothing was sent ({what})."

    def start(self) -> Tuple[bool, str]:
        if self._listener is not None:
            return True, "Pointer tracking is already running."
        try:
            from pynput import mouse  # type: ignore

            self._controller = mouse.Controller()
            listener = mouse.Listener(on_move=self._on_move, on_click=self._on_click)
            listener.daemon = True
            listener.start()
            self._listener = listener
        except Exception as exc:  # missing dependency or OS permission
            self._listener = None
            message = f"Pointer tracking unavailable: {exc}"
            self.error.emit(message)
            return False, message
        return True, "Pointer tracking started."

    def stop(self) -> None:
        listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass
        self._controller = None

    def click(self) -> Tuple[bool, str]:
        if self.dry_run:
            return self._dry("click")
        if self._controller is None:
            return False, "Pointer tracking is not running."
        try:
            from pynput.mouse import Button  # type: ignore

            self._controller.click(Button.left)
            return True, "clicked"
        except Exception as exc:
            return False, f"Could not click: {exc}"

    def right_click(self) -> Tuple[bool, str]:
        if self.dry_run:
            return self._dry("right click")
        if self._controller is None:
            return False, "Pointer tracking is not running."
        try:
            from pynput.mouse import Button  # type: ignore

            self._controller.click(Button.right)
            return True, "right clicked"
        except Exception as exc:
            return False, f"Could not right click: {exc}"

    def double_click(self) -> Tuple[bool, str]:
        if self.dry_run:
            return self._dry("double click")
        if self._controller is None:
            return False, "Pointer tracking is not running."
        try:
            import time

            from pynput.mouse import Button  # type: ignore

            # Two real clicks with the gap a hand would leave, so the system
            # reports a double click instead of two unrelated clicks.
            for _ in range(2):
                self._controller.press(Button.left)
                self._controller.release(Button.left)
                time.sleep(0.07)
            return True, "double clicked"
        except Exception as exc:
            return False, f"Could not double click: {exc}"

    def press(self) -> Tuple[bool, str]:
        """Hold the left button down (start of a drag)."""
        if self.dry_run:
            return self._dry("button down")
        if self._controller is None:
            return False, "Pointer tracking is not running."
        try:
            from pynput.mouse import Button  # type: ignore

            self._controller.press(Button.left)
            return True, "button held down"
        except Exception as exc:
            return False, f"Could not hold the button: {exc}"

    def release(self) -> Tuple[bool, str]:
        """Let go of the held left button (end of a drag)."""
        if self.dry_run:
            return self._dry("button up")
        if self._controller is None:
            return False, "Pointer tracking is not running."
        try:
            from pynput.mouse import Button  # type: ignore

            self._controller.release(Button.left)
            return True, "button released"
        except Exception as exc:
            return False, f"Could not release the button: {exc}"

    def move_to(self, x: int, y: int) -> Tuple[bool, str]:
        if self.dry_run:
            return self._dry("move")
        try:
            from pynput.mouse import Controller  # type: ignore

            self._controller = self._controller or Controller()
            self._controller.position = (int(x), int(y))
            return True, "moved"
        except Exception as exc:
            return False, f"Could not move the pointer: {exc}"

    def scroll(self, direction: str, steps: int = 3) -> Tuple[bool, str]:
        if self.dry_run:
            return self._dry("scroll")
        try:
            from pynput.mouse import Controller  # type: ignore

            self._controller = self._controller or Controller()
            amount = -abs(int(steps)) if direction == "down" else abs(int(steps))
            self._controller.scroll(0, amount)
            return True, f"scrolled {direction}"
        except Exception as exc:
            return False, f"Could not scroll: {exc}"

    def send_key(self, name: str) -> Tuple[bool, str]:
        if self.dry_run:
            return self._dry("key")
        key = (name or "").strip().lower()
        try:
            from pynput.keyboard import Controller, Key  # type: ignore

            keyboard = Controller()
            shift = key.startswith("shift+")
            base = key[6:] if shift else key
            aliases = {
                "escape": "esc",
                "return": "enter",
                "del": "delete",
                "page_down": "page_down",
                "pagedown": "page_down",
                "pageup": "page_up",
            }
            base = aliases.get(base, base)
            special = getattr(Key, base, None)
            if special is None:
                return False, f"Unknown key: {name}"
            if shift:
                with keyboard.pressed(Key.shift):
                    keyboard.press(special)
                    keyboard.release(special)
            else:
                keyboard.press(special)
                keyboard.release(special)
            return True, f"sent {key}"
        except Exception as exc:
            return False, f"Could not send the key: {exc}"

    def type_text(self, text: str) -> Tuple[bool, str]:
        if self.dry_run:
            return self._dry("typing")
        try:
            from pynput.keyboard import Controller  # type: ignore

            Controller().type(str(text))
            return True, "typed"
        except Exception as exc:
            return False, f"Could not type: {exc}"

    # ---- listener callbacks (worker thread) ----
    def _on_move(self, x: int, y: int) -> None:
        self.moved.emit(int(x), int(y))

    def _on_click(self, x: int, y: int, button, pressed: bool) -> None:
        if pressed:
            self.mouse_clicked.emit(int(x), int(y))


class GlobalHotkeys(QObject):
    """Optional app-wide function keys, so helpers do not need the mouse."""

    triggered = pyqtSignal(str)

    KEYMAP = {
        "f6": "read_clipboard",
        "f7": "scan",
        "f8": "keyboard",
        "f9": "stop_all",
        "f10": "voice",
    }

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._listener = None

    def start(self) -> Tuple[bool, str]:
        if self._listener is not None:
            return True, "Global keys already running."
        try:
            from pynput import keyboard  # type: ignore

            def on_press(key) -> None:
                name = getattr(key, "name", None)
                if name in self.KEYMAP:
                    self.triggered.emit(self.KEYMAP[name])

            listener = keyboard.Listener(on_press=on_press)
            listener.daemon = True
            listener.start()
            self._listener = listener
        except Exception as exc:
            self._listener = None
            return False, f"Global keys unavailable: {exc}"
        return True, "Global keys running."

    def stop(self) -> None:
        listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass

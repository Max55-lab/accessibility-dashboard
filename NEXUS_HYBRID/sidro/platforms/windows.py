from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
from typing import Any, List, Optional, Tuple

from .base import PlatformAdapter, AccessibleControl, WindowRef


def _window_pid(hwnd: int) -> int:
    """Which process owns this window (0 when Windows cannot say)."""
    if not hwnd or os.name != "nt":
        return 0
    try:
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))  # type: ignore[attr-defined]
        return int(pid.value)
    except Exception:
        return 0


class WindowsAdapter(PlatformAdapter):
    platform_name = "Windows UI Automation"
    scans_front_controls = True
    can_capture_window = True

    # Controls worth showing in a scan grid or a spoken list.
    USEFUL_ROLES = {
        "Button",
        "SplitButton",
        "Edit",
        "CheckBox",
        "ComboBox",
        "ListItem",
        "MenuItem",
        "TabItem",
        "Hyperlink",
        "RadioButton",
        "TreeItem",
        "Document",
        "Spinner",
        "Slider",
    }

    def __init__(self) -> None:
        self._desktop = None
        self.error = ""
        self._front: Optional[WindowRef] = None
        self._pid = os.getpid()
        try:
            from pywinauto import Desktop  # type: ignore

            self._desktop = Desktop
        except Exception as exc:
            self.error = str(exc)

    def availability(self):
        if self._desktop is None:
            return False, f"Install Windows adapter dependency: pip install pywinauto pywin32 ({self.error})"
        return True, "Windows UI Automation adapter is ready (pywinauto)."

    # ---------- remembering the app the user was in ----------
    def remember_foreground(self) -> None:
        """Remember the front window unless it belongs to SIDRO itself.

        Scanning opens a full-screen grid, which takes the focus; without this
        the adapter would only ever see SIDRO. Two cheap Win32 calls, no hooks.
        """
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            hwnd = int(user32.GetForegroundWindow())
            if not hwnd:
                return
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in (0, self._pid):
                return
            title = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, title, 512)
            name = (title.value or "").strip()
            if not name:
                return
            self._front = WindowRef(title=name, handle=hwnd)
        except Exception:
            pass

    def front_window(self) -> Optional[WindowRef]:
        return self._front

    # ---------- looking at one window ----------
    def _window(self, window: Optional[WindowRef]) -> Any:
        if self._desktop is None:
            raise RuntimeError(self.error or "pywinauto is not installed.")
        if window is None:
            return self._desktop(backend="uia").get_active()
        handle = window.handle
        if hasattr(handle, "descendants"):
            return handle  # already a pywinauto wrapper
        hwnd = int(handle)
        try:
            from pywinauto.controls.uiawrapper import UIAWrapper  # type: ignore
            from pywinauto.uia_element_info import UIAElementInfo  # type: ignore

            return UIAWrapper(UIAElementInfo(hwnd))
        except Exception:
            return self._desktop(backend="uia").window(handle=hwnd)

    def get_controls(self, window: Optional[WindowRef] = None) -> List[AccessibleControl]:
        target = self._window(window)
        controls: List[AccessibleControl] = []
        seen = 0
        for element in target.descendants():
            if seen >= 400:
                break
            try:
                info = element.element_info
                label = (getattr(info, "name", "") or "").strip()
                role = getattr(info, "control_type", "") or "Control"
                if role not in self.USEFUL_ROLES:
                    continue
                try:
                    enabled = bool(element.is_enabled())
                except Exception:
                    enabled = True
                # The rectangle lets the head tracker snap the pointer onto a
                # control instead of asking for pixel-precise head movement.
                rect = None
                try:
                    box = element.rectangle()
                    if box and box.right > box.left and box.bottom > box.top:
                        rect = (
                            int(box.left),
                            int(box.top),
                            int(box.right - box.left),
                            int(box.bottom - box.top),
                        )
                except Exception:
                    rect = None
                controls.append(
                    AccessibleControl(
                        label=label or role,
                        role=role,
                        handle=element,
                        enabled=enabled,
                        rect=rect,
                    )
                )
                seen += 1
            except Exception:
                continue
        # The same control can be reached by several paths; keep one per name.
        uniq: List[AccessibleControl] = []
        seen_keys = set()
        for c in controls:
            key = (c.role, c.label)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            uniq.append(c)
        return uniq

    def focus(self, control: AccessibleControl) -> None:
        control.handle.set_focus()

    def activate(self, control: AccessibleControl) -> None:
        if not control.enabled:
            raise RuntimeError("Control is disabled.")
        if control.role in ("Edit", "Document"):
            # Text fields have nothing to invoke; focus is what a user wants.
            control.handle.set_focus()
            return
        # Prefer the control's own accessibility pattern; fall back to a click.
        for pattern in ("invoke", "select", "toggle"):
            try:
                getattr(control.handle, pattern)()
                return
            except Exception:
                continue
        control.handle.click_input()

    def list_windows(self) -> List[WindowRef]:
        """Visible windows of other programs; SIDRO's own are left out."""
        if self._desktop is None:
            return []
        out: List[WindowRef] = []
        try:
            windows = self._desktop(backend="uia").windows()
        except Exception:
            return []
        shell_titles = {"taskbar", "program manager", "default ime", "msctfime ui", "start"}
        for window in windows:
            try:
                if not window.is_visible():
                    continue
                title = (window.window_text() or "").strip()
                if not title or title.lower() in shell_titles:
                    continue
                hwnd = int(getattr(window.element_info, "handle", 0) or 0)
                pid = _window_pid(hwnd)
                if pid == self._pid:
                    continue  # never offer its own window, as a target or to read
                out.append(WindowRef(title=title, handle=window, pid=pid, window_id=hwnd))
            except Exception:
                continue
        return out

    def window_rect(self, window: WindowRef) -> Optional[Tuple[int, int, int, int]]:
        """Screen rectangle in physical pixels (Qt divides by the screen scale)."""
        hwnd = int(getattr(window, "window_id", 0) or 0)
        if not hwnd:
            return None
        try:
            rect = ctypes.wintypes.RECT()
            if not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):  # type: ignore[attr-defined]
                return None
            width = int(rect.right - rect.left)
            height = int(rect.bottom - rect.top)
            if width < 8 or height < 8:
                return None
            return (int(rect.left), int(rect.top), width, height)
        except Exception:
            return None

    def activate_window(self, window: WindowRef) -> None:
        handle = window.handle
        if not hasattr(handle, "set_focus"):
            handle = self._window(window)
        handle.set_focus()

    def open_accessibility_settings(self):
        try:
            os.startfile("ms-settings:easeofaccess")  # type: ignore[attr-defined]
            return True, "Opened Windows Accessibility settings."
        except Exception as exc:
            return False, str(exc)

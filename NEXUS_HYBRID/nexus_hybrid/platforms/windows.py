from __future__ import annotations
import os
from typing import List
from .base import PlatformAdapter, AccessibleControl, WindowRef


class WindowsAdapter(PlatformAdapter):
    platform_name = "Windows UI Automation"

    def __init__(self) -> None:
        self._desktop = None
        self.error = ""
        try:
            from pywinauto import Desktop  # type: ignore

            self._desktop = Desktop
        except Exception as exc:
            self.error = str(exc)

    def availability(self):
        if self._desktop is None:
            return False, f"Install Windows adapter dependency: pip install pywinauto pywin32 ({self.error})"
        return True, "Windows UI Automation adapter is ready (pywinauto)."

    def _active_window(self):
        if self._desktop is None:
            raise RuntimeError(self.error or "pywinauto is not installed.")
        return self._desktop(backend="uia").get_active()

    def get_controls(self) -> List[AccessibleControl]:
        window = self._active_window()
        controls: List[AccessibleControl] = []
        seen = 0
        for element in window.descendants():
            if seen >= 250:
                break
            try:
                info = element.element_info
                label = (getattr(info, "name", "") or "").strip()
                role = getattr(info, "control_type", "") or "Control"
                enabled = True
                try:
                    enabled = bool(element.is_enabled())
                except Exception:
                    enabled = True
                # Keep useful controls, avoid empty noise.
                useful_roles = {"Button", "Edit", "CheckBox", "ComboBox", "ListItem", "MenuItem", "TabItem", "Hyperlink", "RadioButton", "TreeItem"}
                if label or role in useful_roles:
                    controls.append(AccessibleControl(label=label or role, role=role, handle=element, enabled=enabled))
                    seen += 1
            except Exception:
                continue
        # The same control can be reached by several paths; keep one per name.
        uniq = []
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
        # Prefer the control's own accessibility pattern; fall back to a click.
        for pattern in ("invoke", "toggle", "select"):
            try:
                getattr(control.handle, pattern)()
                return
            except Exception:
                continue
        control.handle.click_input()

    def list_windows(self) -> List[WindowRef]:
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
                out.append(WindowRef(title=title, handle=window))
            except Exception:
                continue
        return out

    def activate_window(self, window: WindowRef) -> None:
        window.handle.set_focus()

    def open_accessibility_settings(self):
        try:
            os.startfile("ms-settings:easeofaccess")  # type: ignore[attr-defined]
            return True, "Opened Windows Accessibility settings."
        except Exception as exc:
            return False, str(exc)

from __future__ import annotations

import os
import subprocess
import tempfile
from typing import Any, List, Optional, Tuple

from .base import AccessibleControl, PlatformAdapter, WindowRef

# CoreGraphics lists desktop furniture (menu bar, wallpaper, Dock) too; these
# owners and any window above layer 0 are not things the user can switch to.
IGNORED_OWNERS = {
    "window server",
    "dock",
    "systemuiserver",
    "control center",
    "controlcenter",
    "notification center",
    "notificationcenter",
    "wallpaper",
    "spotlight",
}

# The rest of the app speaks the same friendly role names as the Windows
# adapter, so scanning filters and spoken lists behave the same on every OS.
AX_ROLE_NAMES = {
    "AXButton": "Button",
    "AXCheckBox": "CheckBox",
    "AXRadioButton": "RadioButton",
    "AXPopUpButton": "ComboBox",
    "AXComboBox": "ComboBox",
    "AXMenuButton": "Button",
    "AXMenuItem": "MenuItem",
    "AXLink": "Hyperlink",
    "AXTextField": "Edit",
    "AXSearchField": "Edit",
    "AXSecureTextField": "Edit",
    "AXTextArea": "Document",
    "AXSlider": "Slider",
    "AXIncrementor": "Spinner",
    "AXRow": "ListItem",
    "AXCell": "ListItem",
    "AXTabGroup": "TabGroup",
    "AXTable": "Table",
    "AXOutline": "Tree",
    "AXList": "List",
    "AXGroup": "Group",
    "AXScrollArea": "Pane",
    "AXWindow": "Window",
    "AXSheet": "Dialog",
    "AXDialog": "Dialog",
}

TEXT_ROLES = {"AXTextField", "AXSearchField", "AXSecureTextField", "AXTextArea", "AXComboBox"}
PRESS_ACTIONS = ("AXPress", "AXConfirm", "AXOpen")


def friendly_role(role: Any) -> str:
    """Turn ``AXButton`` into ``Button`` so the rest of the app can filter it."""
    raw = str(role or "").strip()
    if not raw:
        return "Control"
    if raw in AX_ROLE_NAMES:
        return AX_ROLE_NAMES[raw]
    return raw[2:] if raw.startswith("AX") and len(raw) > 2 else raw


def window_rect_from_bounds(bounds: Any) -> Optional[Tuple[int, int, int, int]]:
    """Read a CoreGraphics ``kCGWindowBounds`` dictionary as (x, y, w, h)."""
    if not isinstance(bounds, dict):
        return None
    try:
        x = int(round(float(bounds.get("X", 0))))
        y = int(round(float(bounds.get("Y", 0))))
        width = int(round(float(bounds.get("Width", 0))))
        height = int(round(float(bounds.get("Height", 0))))
    except (TypeError, ValueError):
        return None
    if width < 8 or height < 8:
        return None
    return x, y, width, height


def visible_window_rows(raw: List[dict], exclude_pid: Optional[int] = None) -> List[dict]:
    """Filter CoreGraphics window info down to real, switchable app windows.

    Kept pure (plain dicts in, plain dicts out) so it can be tested without a
    Mac: each row carries kCGWindowName, kCGWindowOwnerName, kCGWindowOwnerPID,
    kCGWindowLayer, kCGWindowNumber and kCGWindowBounds.
    """
    rows: List[dict] = []
    seen = set()
    for info in raw:
        try:
            layer = int(info.get("kCGWindowLayer", 0) or 0)
        except (TypeError, ValueError):
            continue
        if layer != 0:
            continue
        title = str(info.get("kCGWindowName") or "").strip()
        owner = str(info.get("kCGWindowOwnerName") or "").strip()
        pid = info.get("kCGWindowOwnerPID")
        if not title or pid is None:
            continue
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            continue
        if exclude_pid is not None and pid == int(exclude_pid):
            continue
        if owner.lower() in IGNORED_OWNERS:
            continue
        key = (pid, title)
        if key in seen:
            continue
        seen.add(key)
        number = info.get("kCGWindowNumber")
        try:
            number = int(number) if number is not None else 0
        except (TypeError, ValueError):
            number = 0
        rows.append(
            {
                "title": title,
                "owner": owner,
                "pid": pid,
                "number": number,
                "bounds": info.get("kCGWindowBounds") or {},
            }
        )
    return rows


class MacOSAdapter(PlatformAdapter):
    platform_name = "macOS Accessibility (AX)"
    scans_front_controls = True
    can_capture_window = True
    window_rect_is_logical = True

    def __init__(self) -> None:
        self.Quartz = None
        self.NSWorkspace = None
        self.NSRunningApplication = None
        self.error = ""
        self._own_pid = os.getpid()
        self._front: Optional[WindowRef] = None
        try:
            import Quartz  # type: ignore
            from AppKit import NSRunningApplication, NSWorkspace  # type: ignore

            self.Quartz = Quartz
            self.NSWorkspace = NSWorkspace
            self.NSRunningApplication = NSRunningApplication
        except Exception as exc:
            self.error = str(exc)

    # ------------------------------------------------------------ permissions
    def _trusted(self) -> bool:
        if self.Quartz is None:
            return False
        try:
            return bool(self.Quartz.AXIsProcessTrusted())
        except Exception:
            return False

    def input_monitoring(self) -> Optional[bool]:
        """Whether this process may listen to pointer and key events (None = unknown)."""
        if self.Quartz is None:
            return None
        check = getattr(self.Quartz, "CGPreflightListenEventAccess", None)
        if check is None:
            return None
        try:
            return bool(check())
        except Exception:
            return None

    def screen_recording(self) -> Optional[bool]:
        """Whether this process may photograph another app's window (None = unknown)."""
        if self.Quartz is None:
            return None
        check = getattr(self.Quartz, "CGPreflightScreenCaptureAccess", None)
        if check is None:
            return None
        try:
            return bool(check())
        except Exception:
            return None

    def availability(self):
        if self.Quartz is None:
            return False, (
                "Install pyobjc-framework-Quartz and pyobjc-framework-Cocoa "
                "for the accessibility tree and window switching."
            )
        if not self._trusted():
            return False, (
                "Grant Accessibility permission in System Settings > Privacy & Security > "
                "Accessibility, then reopen SIDRO."
            )
        if self.input_monitoring() is False:
            return True, (
                "Accessibility is ready. Also allow Input Monitoring in System Settings > "
                "Privacy & Security > Input Monitoring so Click for me can see the pointer."
            )
        return True, "macOS AX adapter is ready."

    def extra_checks(self):
        """Permission checks that only exist on macOS, shown by the self-test."""
        checks = []
        monitoring = self.input_monitoring()
        if monitoring is not None:
            checks.append(
                (
                    "Input Monitoring permission",
                    monitoring,
                    "pointer and key events are allowed"
                    if monitoring
                    else "allow SIDRO (or Python) in System Settings > Privacy & Security > Input Monitoring",
                )
            )
        recording = self.screen_recording()
        if recording is not None:
            checks.append(
                (
                    "Screen Recording permission",
                    recording,
                    "window reading can photograph one window"
                    if recording
                    else "only 'Read one window' needs this; allow it in System Settings > Privacy & Security > Screen Recording",
                    True,
                )
            )
        return checks

    # ------------------------------------------------------------ AX plumbing
    def _copy(self, element, attr):
        if element is None:
            return None
        try:
            err, value = self.Quartz.AXUIElementCopyAttributeValue(element, attr, None)
        except Exception:
            return None
        return value if err == 0 else None

    def _set(self, element, attr, value) -> bool:
        if element is None:
            return False
        try:
            return self.Quartz.AXUIElementSetAttributeValue(element, attr, value) == 0
        except Exception:
            return False

    def _app_element(self, pid: int):
        if self.Quartz is None:
            raise RuntimeError(self.error or "The macOS accessibility bindings are missing.")
        return self.Quartz.AXUIElementCreateApplication(int(pid))

    def _frontmost(self):
        if self.NSWorkspace is None:
            return None
        try:
            return self.NSWorkspace.sharedWorkspace().frontmostApplication()
        except Exception:
            return None

    def _focused_window(self):
        ok, msg = self.availability()
        if not ok:
            raise RuntimeError(msg)
        app = self._frontmost()
        if app is None:
            raise RuntimeError("No frontmost application.")
        app_ax = self._app_element(app.processIdentifier())
        win = self._copy(app_ax, "AXFocusedWindow") or self._copy(app_ax, "AXMainWindow")
        return win or app_ax

    def _window_title(self, window) -> str:
        return str(self._copy(window, "AXTitle") or "").strip()

    def _resolve_window(self, window: Optional[WindowRef]):
        """The AX window for a remembered window, else the focused one."""
        if window is None:
            return self._focused_window()
        pid = self._pid_for(window)
        if not pid:
            raise RuntimeError("Refresh the window list and pick a window again.")
        app_ax = self._app_element(pid)
        wanted = (window.title or "").strip()
        candidates = list(self._copy(app_ax, "AXWindows") or [])

        # Prefer an exact title match; titles can change (an edited document),
        # so fall back to the app's focused or main window.
        for candidate in candidates:
            if wanted and self._window_title(candidate) == wanted:
                return candidate
        for attr in ("AXFocusedWindow", "AXMainWindow"):
            candidate = self._copy(app_ax, attr)
            if candidate is not None:
                return candidate
        if candidates:
            return candidates[0]
        return app_ax

    @staticmethod
    def _pid_for(window: WindowRef) -> int:
        pid = int(getattr(window, "pid", 0) or 0)
        if pid:
            return pid
        handle = window.handle
        if isinstance(handle, dict):
            try:
                return int(handle.get("pid") or 0)
            except (TypeError, ValueError):
                return 0
        return 0

    def _label(self, node, role: str) -> str:
        title = str(self._copy(node, "AXTitle") or "").strip()
        description = str(self._copy(node, "AXDescription") or "").strip()
        if title or description:
            return title or description
        # Text fields usually have their content in AXValue and no title.
        if role in TEXT_ROLES:
            value = self._copy(node, "AXValue")
            if value is not None:
                return str(value).strip()
        return ""

    def get_controls(self, window: Optional[WindowRef] = None) -> List[AccessibleControl]:
        root = self._resolve_window(window)
        out: List[AccessibleControl] = []
        seen = set()
        stack = [(root, 0)]
        visited = 0
        while stack and len(out) < 250 and visited < 600:
            node, depth = stack.pop()
            visited += 1
            if depth > 14:
                continue
            role = str(self._copy(node, "AXRole") or "AXElement")
            friendly = friendly_role(role)
            label = self._label(node, role)
            if label:
                enabled = self._copy(node, "AXEnabled")
                enabled = True if enabled is None else bool(enabled)
                key = (friendly, label)
                if key not in seen:
                    seen.add(key)
                    out.append(
                        AccessibleControl(
                            label=label,
                            role=friendly,
                            handle=node,
                            enabled=enabled,
                        )
                    )
            children = self._copy(node, "AXChildren") or []
            for child in list(children)[:80]:
                stack.append((child, depth + 1))
        return out

    def focus(self, control: AccessibleControl) -> None:
        if self._set(control.handle, "AXFocused", True):
            return
        raise RuntimeError("macOS refused focus for this element.")

    def activate(self, control: AccessibleControl) -> None:
        if not control.enabled:
            raise RuntimeError("Control is disabled.")
        role = str(self._copy(control.handle, "AXRole") or "")
        if role in TEXT_ROLES:
            # A text field has nothing to press; focusing it is what a user wants.
            self.focus(control)
            return
        problems: List[str] = []
        for action in PRESS_ACTIONS:
            try:
                err = self.Quartz.AXUIElementPerformAction(control.handle, action)
            except Exception as exc:
                problems.append(f"{action}: {exc}")
                continue
            if err == 0:
                return
            problems.append(f"{action} returned {err}")
        raise RuntimeError(
            "macOS refused to press this element. " + "; ".join(problems)
            if problems
            else "Element does not support a press action."
        )

    # ------------------------------------------------ remembering the app used
    def remember_foreground(self) -> None:
        """Track the last app that is not SIDRO, for scanning and Undo."""
        if self.Quartz is None or self.NSWorkspace is None:
            return
        try:
            app = self._frontmost()
            if app is None:
                return
            pid = int(app.processIdentifier())
            if pid in (0, self._own_pid):
                return
            app_ax = self._app_element(pid)
            window = self._copy(app_ax, "AXFocusedWindow") or self._copy(app_ax, "AXMainWindow")
            title = self._window_title(window) if window is not None else ""
            owner = str(app.localizedName() or "").strip()
            title = title or owner
            if not title:
                return
            if self._front is not None and self._front.pid == pid and self._front.title == title:
                return  # unchanged; avoid rebuilding the row every 800 ms
            self._front = WindowRef(
                title=title,
                handle={"title": title, "owner": owner, "pid": pid, "number": 0},
                pid=pid,
                window_id=0,
            )
        except Exception:
            pass

    def front_window(self) -> Optional[WindowRef]:
        return self._front

    # ------------------------------------------------------------ windows
    def list_windows(self) -> List[WindowRef]:
        if self.Quartz is None:
            return []
        try:
            options = (
                self.Quartz.kCGWindowListOptionOnScreenOnly
                | self.Quartz.kCGWindowListExcludeDesktopElements
            )
            raw = self.Quartz.CGWindowListCopyWindowInfo(options, self.Quartz.kCGNullWindowID)
        except Exception:
            return []
        rows = visible_window_rows([dict(info) for info in (raw or [])], exclude_pid=self._own_pid)
        return [
            WindowRef(
                title=row["title"],
                handle=row,
                pid=row["pid"],
                window_id=int(row.get("number") or 0),
            )
            for row in rows
        ]

    def activate_window(self, window: WindowRef) -> None:
        pid = self._pid_for(window)
        if not pid:
            raise RuntimeError("Refresh the window list and pick a window again.")
        if self.Quartz is None:
            raise RuntimeError(self.error or "The macOS accessibility bindings are missing.")
        if self.NSRunningApplication is None:
            raise RuntimeError("Install pyobjc-framework-Cocoa to switch windows on macOS.")
        app = self.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if app is None:
            raise RuntimeError("That application is no longer running.")
        # NSApplicationActivateAllWindows | NSApplicationActivateIgnoringOtherApps
        activated = bool(app.activateWithOptions_(3))
        self._raise_window(pid, window.title)
        if not activated:
            try:
                if not bool(app.isActive()):
                    raise RuntimeError("macOS refused to bring that window to the front.")
            except RuntimeError:
                raise
            except Exception:
                pass

    def _raise_window(self, pid: int, title: str) -> None:
        """Raise the matching window of that app; the app activation is the fallback."""
        try:
            app_ax = self._app_element(pid)
            windows = list(self._copy(app_ax, "AXWindows") or [])
            fallback = windows[0] if windows else None
            for candidate in windows:
                if title and self._window_title(candidate) == title:
                    self.Quartz.AXUIElementPerformAction(candidate, "AXRaise")
                    self._set(candidate, "AXFocused", True)
                    return
            if fallback is not None:
                self.Quartz.AXUIElementPerformAction(fallback, "AXRaise")
                self._set(fallback, "AXFocused", True)
        except Exception:
            return

    def _window_info(self, window: WindowRef) -> Optional[dict]:
        number = int(getattr(window, "window_id", 0) or 0)
        handle = window.handle
        if isinstance(handle, dict):
            if not number:
                try:
                    number = int(handle.get("number") or 0)
                except (TypeError, ValueError):
                    number = 0
            if handle.get("bounds"):
                return handle
        if self.Quartz is None or not number:
            return None
        try:
            raw = self.Quartz.CGWindowListCopyWindowInfo(
                self.Quartz.kCGWindowListOptionIncludingWindow, number
            )
        except Exception:
            return None
        for info in raw or []:
            row = dict(info)
            try:
                if int(row.get("kCGWindowNumber") or 0) == number:
                    return row
            except (TypeError, ValueError):
                continue
        return None

    def window_rect(self, window: WindowRef) -> Optional[Tuple[int, int, int, int]]:
        info = self._window_info(window)
        if info is None:
            return None
        return window_rect_from_bounds(info.get("kCGWindowBounds"))

    def capture_window(self, window: WindowRef) -> Optional[bytes]:
        """Photograph one window with macOS's own tool, without the desktop around it."""
        number = int(getattr(window, "window_id", 0) or 0)
        handle = window.handle
        if not number and isinstance(handle, dict):
            try:
                number = int(handle.get("number") or 0)
            except (TypeError, ValueError):
                number = 0
        if not number:
            return None
        path = ""
        try:
            fd, path = tempfile.mkstemp(prefix="sidro_window_", suffix=".png")
            os.close(fd)
            result = subprocess.run(
                ["screencapture", "-x", "-o", f"-l{number}", path],
                capture_output=True,
                timeout=15,
            )
            if result.returncode != 0:
                return None
            with open(path, "rb") as image:
                return image.read()
        except Exception:
            return None
        finally:
            if path:
                try:
                    os.unlink(path)
                except Exception:
                    pass

    # ------------------------------------------------------------ settings
    def open_privacy_settings(self, pane: str = "accessibility") -> Tuple[bool, str]:
        """Open the exact macOS privacy pane the user needs next."""
        panes = {
            "accessibility": ("Privacy_Accessibility", "Accessibility"),
            "input": ("Privacy_ListenEvent", "Input Monitoring"),
            "screen": ("Privacy_ScreenCapture", "Screen Recording"),
            "microphone": ("Privacy_Microphone", "Microphone"),
        }
        anchor, name = panes.get(pane, panes["accessibility"])
        try:
            subprocess.Popen(
                ["open", f"x-apple.systempreferences:com.apple.preference.security?{anchor}"]
            )
            return True, f"Opened macOS {name} settings."
        except Exception as exc:
            return False, str(exc)

    def open_accessibility_settings(self):
        return self.open_privacy_settings("accessibility")

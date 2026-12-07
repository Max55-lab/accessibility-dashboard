from __future__ import annotations

import subprocess
from typing import List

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


def visible_window_rows(raw: List[dict]) -> List[dict]:
    """Filter CoreGraphics window info down to real, switchable app windows.

    Kept pure (plain dicts in, plain dicts out) so it can be tested without a
    Mac: each row carries kCGWindowName, kCGWindowOwnerName, kCGWindowOwnerPID,
    kCGWindowLayer and kCGWindowNumber.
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
        if owner.lower() in IGNORED_OWNERS:
            continue
        key = (int(pid), title)
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            {
                "title": title,
                "owner": owner,
                "pid": int(pid),
                "number": info.get("kCGWindowNumber"),
            }
        )
    return rows


class MacOSAdapter(PlatformAdapter):
    platform_name = "macOS Accessibility (AX)"

    def __init__(self) -> None:
        self.Quartz = None
        self.NSWorkspace = None
        self.NSRunningApplication = None
        self.error = ""
        try:
            import Quartz  # type: ignore
            from AppKit import NSRunningApplication, NSWorkspace  # type: ignore

            self.Quartz = Quartz
            self.NSWorkspace = NSWorkspace
            self.NSRunningApplication = NSRunningApplication
        except Exception as exc:
            self.error = str(exc)

    def availability(self):
        if self.Quartz is None:
            return False, "Install pyobjc-framework-Quartz and pyobjc-framework-Cocoa."
        try:
            trusted = bool(self.Quartz.AXIsProcessTrusted())
        except Exception:
            trusted = False
        if not trusted:
            return False, "Grant Accessibility permission in System Settings > Privacy & Security > Accessibility."
        return True, "macOS AX adapter is ready."

    def _copy(self, element, attr):
        err, value = self.Quartz.AXUIElementCopyAttributeValue(element, attr, None)
        if err != 0:
            return None
        return value

    def _focused_window(self):
        ok, msg = self.availability()
        if not ok:
            raise RuntimeError(msg)
        app = self.NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None:
            raise RuntimeError("No frontmost application.")
        app_ax = self.Quartz.AXUIElementCreateApplication(app.processIdentifier())
        win = self._copy(app_ax, "AXFocusedWindow")
        return win or app_ax

    def get_controls(self) -> List[AccessibleControl]:
        root = self._focused_window()
        out: List[AccessibleControl] = []
        stack = [(root, 0)]
        while stack and len(out) < 250:
            node, depth = stack.pop()
            if depth > 12:
                continue
            role = str(self._copy(node, "AXRole") or "AXElement")
            title = self._copy(node, "AXTitle") or self._copy(node, "AXDescription") or ""
            label = str(title).strip() or role
            useful = {"AXButton", "AXTextField", "AXTextArea", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuItem", "AXLink", "AXTab"}
            if label and (role in useful or self._copy(node, "AXTitle") or self._copy(node, "AXDescription")):
                out.append(AccessibleControl(label=label, role=role, handle=node, enabled=True))
            children = self._copy(node, "AXChildren") or []
            for child in list(children)[:50]:
                stack.append((child, depth + 1))
        # de-dup
        uniq = []
        seen = set()
        for c in out:
            k = (c.role, c.label)
            if k in seen:
                continue
            seen.add(k)
            uniq.append(c)
        return uniq

    def focus(self, control: AccessibleControl) -> None:
        err = self.Quartz.AXUIElementSetAttributeValue(control.handle, "AXFocused", True)
        if err != 0:
            # try AXPress fallback not appropriate for focus; report clearly
            raise RuntimeError("macOS refused focus for this element.")

    def activate(self, control: AccessibleControl) -> None:
        err = self.Quartz.AXUIElementPerformAction(control.handle, "AXPress")
        if err != 0:
            raise RuntimeError("Element does not support AXPress or action failed.")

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
        return [
            WindowRef(title=row["title"], handle=row)
            for row in visible_window_rows([dict(info) for info in (raw or [])])
        ]

    def activate_window(self, window: WindowRef) -> None:
        handle = window.handle
        if not isinstance(handle, dict) or "pid" not in handle:
            raise RuntimeError("Refresh the window list and pick a window again.")
        if self.Quartz is None:
            raise RuntimeError(self.error or "The macOS accessibility bindings are missing.")
        pid = int(handle["pid"])
        self._raise_window(pid, window.title)
        self._foreground_app(pid)

    def _raise_window(self, pid: int, title: str) -> None:
        """Raise the matching window of that app; the app activation below is the fallback."""
        try:
            app_ax = self.Quartz.AXUIElementCreateApplication(pid)
            for candidate in self._copy(app_ax, "AXWindows") or []:
                if str(self._copy(candidate, "AXTitle") or "").strip() == title:
                    self.Quartz.AXUIElementPerformAction(candidate, "AXRaise")
                    return
        except Exception:
            return

    def _foreground_app(self, pid: int) -> None:
        if self.NSRunningApplication is None:
            raise RuntimeError("Install pyobjc-framework-Cocoa to switch windows on macOS.")
        app = self.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if app is None:
            raise RuntimeError("That application is no longer running.")
        # NSApplicationActivateIgnoringOtherApps == 1 << 1
        if not app.activateWithOptions_(2):
            raise RuntimeError("macOS refused to bring that window to the front.")

    def open_accessibility_settings(self):
        try:
            subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"])
            return True, "Opened macOS Accessibility settings."
        except Exception as exc:
            return False, str(exc)

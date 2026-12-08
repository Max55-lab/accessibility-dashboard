from __future__ import annotations

import shutil
import subprocess
from typing import List

from .base import AccessibleControl, PlatformAdapter, WindowRef

# AT-SPI roles that represent a window the user can switch to.
WINDOW_ROLES = ("frame", "dialog", "alert", "window")


def is_task_window(role: str, name: str) -> bool:
    """Whether an AT-SPI node is a real window worth listing."""
    if not (name or "").strip():
        return False
    return (role or "").strip().lower() in WINDOW_ROLES


class LinuxAdapter(PlatformAdapter):
    platform_name = "Linux AT-SPI"

    def __init__(self) -> None:
        self.pyatspi = None
        self.error = ""
        try:
            import pyatspi  # type: ignore

            self.pyatspi = pyatspi
        except Exception as exc:
            self.error = str(exc)

    def availability(self):
        if self.pyatspi is None:
            return False, "AT-SPI bindings unavailable. Install python3-pyatspi / pyatspi and enable accessibility bus."
        return True, "Linux AT-SPI adapter is ready."

    def _walk(self, node, depth=0):
        if depth > 12:
            return
        yield node
        try:
            for i in range(min(getattr(node, "childCount", 0), 60)):
                child = node.getChildAtIndex(i)
                if child is not None:
                    yield from self._walk(child, depth + 1)
        except Exception:
            return

    def _active_window(self):
        if self.pyatspi is None:
            raise RuntimeError(self.error or "pyatspi unavailable")
        desktop = self.pyatspi.Registry.getDesktop(0)
        for i in range(desktop.childCount):
            app = desktop.getChildAtIndex(i)
            if app is None:
                continue
            for j in range(getattr(app, "childCount", 0)):
                win = app.getChildAtIndex(j)
                if win is None:
                    continue
                try:
                    state = win.getState()
                    if state.contains(self.pyatspi.STATE_ACTIVE):
                        return win
                except Exception:
                    continue
        raise RuntimeError("No active accessible window found. Check AT-SPI/accessibility settings.")

    def get_controls(self) -> List[AccessibleControl]:
        root = self._active_window()
        out: List[AccessibleControl] = []
        for node in self._walk(root):
            try:
                label = (node.name or "").strip()
                role = node.getRoleName() or "Control"
                useful = {"push button", "button", "check box", "radio button", "combo box", "text", "entry", "menu item", "link", "page tab"}
                if label or role.lower() in useful:
                    out.append(AccessibleControl(label or role, role, node, True))
                if len(out) >= 250:
                    break
            except Exception:
                continue
        return out

    def focus(self, control: AccessibleControl) -> None:
        try:
            comp = control.handle.queryComponent()
            comp.grabFocus()
            return
        except Exception:
            pass
        if not control.handle.grabFocus():
            raise RuntimeError("OS refused focus.")

    def activate(self, control: AccessibleControl) -> None:
        action = control.handle.queryAction()
        if action.nActions <= 0:
            raise RuntimeError("Control exposes no action.")
        names = [action.getName(i).lower() for i in range(action.nActions)]
        for preferred in ("click", "press", "activate", "toggle", "select"):
            if preferred in names:
                action.doAction(names.index(preferred))
                return
        raise RuntimeError(f"No safe action exposed ({names}).")

    # ------------------------------------------------------------ windows
    def _window_nodes(self):
        """Yield AT-SPI nodes that look like switchable windows."""
        if self.pyatspi is None:
            return
        try:
            desktop = self.pyatspi.Registry.getDesktop(0)
        except Exception:
            return
        for i in range(getattr(desktop, "childCount", 0)):
            app = desktop.getChildAtIndex(i)
            if app is None:
                continue
            for j in range(getattr(app, "childCount", 0)):
                win = app.getChildAtIndex(j)
                if win is None:
                    continue
                try:
                    if is_task_window(win.getRoleName(), win.name or ""):
                        yield win
                except Exception:
                    continue

    def list_windows(self) -> List[WindowRef]:
        out: List[WindowRef] = []
        seen = set()
        for win in self._window_nodes():
            try:
                name = (win.name or "").strip()
            except Exception:
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(WindowRef(title=name, handle=win))
        return out

    def activate_window(self, window: WindowRef) -> None:
        target = window.handle
        if target is None:
            raise RuntimeError("Refresh the window list and pick a window again.")
        problems: List[str] = []

        # 1. Most toolkits expose an activate/raise action on the window frame.
        try:
            action = target.queryAction()
            names = [action.getName(i).lower() for i in range(action.nActions)]
            for preferred in ("activate", "raise", "show", "click", "press"):
                if preferred in names:
                    action.doAction(names.index(preferred))
                    return
        except Exception as exc:
            problems.append(f"AT-SPI action: {exc}")

        # 2. Focus the frame through its component interface.
        try:
            target.queryComponent().grabFocus()
            return
        except Exception as exc:
            problems.append(f"AT-SPI focus: {exc}")

        # 3. Window managers that are still reachable through wmctrl.
        if shutil.which("wmctrl"):
            try:
                done = subprocess.run(
                    ["wmctrl", "-a", window.title], capture_output=True, timeout=5
                )
                if done.returncode == 0:
                    return
                problems.append(f"wmctrl exited {done.returncode}")
            except Exception as exc:
                problems.append(f"wmctrl: {exc}")

        raise RuntimeError("Could not switch to that window. " + "; ".join(problems))

    def open_accessibility_settings(self):
        for cmd in (["gnome-control-center", "universal-access"], ["systemsettings"], ["xfce4-settings-manager"]):
            try:
                subprocess.Popen(cmd)
                return True, "Opened desktop settings."
            except Exception:
                continue
        return False, "Could not open settings automatically."

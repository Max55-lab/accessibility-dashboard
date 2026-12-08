"""Snap the head-tracked pointer onto controls the accessibility tree knows.

A webcam gives a coarse, jittery pointer - landing exactly on a button is more
luck than skill. The platform adapter already knows every control's rectangle,
so when the camera pointer comes close to one, the pointer is pulled onto its
centre before the dwell starts. The click then hits the control, not a pixel
next to it.

The accessibility tree is read on a worker thread and cached, because walking
UI Automation on every camera frame would stall the pointer.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

# Roles worth snapping to: things a person means to press.
SNAP_ROLES = {
    "Button",
    "SplitButton",
    "CheckBox",
    "RadioButton",
    "MenuItem",
    "TabItem",
    "Hyperlink",
    "ComboBox",
    "ListItem",
    "TreeItem",
    "Edit",
    "Slider",
    "Spinner",
}

# A huge control (a whole document, a list filling the window) has no
# meaningful centre to aim at, so it is left alone.
MAX_WIDTH_FRACTION = 0.5
MAX_HEIGHT_FRACTION = 0.4


@dataclass(frozen=True)
class Target:
    """One snappable control, in logical screen pixels."""

    label: str
    role: str
    x: int
    y: int


def best_target(
    x: float, y: float, targets: Sequence[Target], radius: float
) -> Optional[Target]:
    """The nearest target within ``radius`` pixels, or None."""
    best: Optional[Target] = None
    best_distance = float(radius)
    for target in targets:
        distance = math.hypot(target.x - x, target.y - y)
        if distance <= best_distance:
            best_distance = distance
            best = target
    return best


def build_targets(
    controls: Sequence,
    desktop_width: int,
    desktop_height: int,
    scale: float = 1.0,
) -> List[Target]:
    """Turn adapter controls into snappable points.

    ``rect`` arrives in physical pixels; the pointer works in logical ones, so
    everything is divided by the screen scale here.
    """
    out: List[Target] = []
    scale = scale if scale > 0 else 1.0
    max_w = desktop_width * MAX_WIDTH_FRACTION
    max_h = desktop_height * MAX_HEIGHT_FRACTION
    for control in controls:
        rect = getattr(control, "rect", None)
        if not rect:
            continue
        if getattr(control, "enabled", True) is False:
            continue
        role = (getattr(control, "role", "") or "").strip()
        if role not in SNAP_ROLES:
            continue
        left, top, width, height = rect
        if width <= 0 or height <= 0:
            continue
        if width / scale > max_w or height / scale > max_h:
            continue
        centre_x = (left + width / 2.0) / scale
        centre_y = (top + height / 2.0) / scale
        out.append(
            Target(
                label=(getattr(control, "label", "") or role).strip(),
                role=role,
                x=int(round(centre_x)),
                y=int(round(centre_y)),
            )
        )
    return out


class TargetSnapper:
    """Keeps a cached list of control centres and snaps a point onto one."""

    def __init__(self, adapter=None, radius_px: int = 48) -> None:
        self.adapter = adapter
        self.radius_px = max(4, int(radius_px))
        self.last_error = ""
        self._targets: List[Target] = []
        self._lock = threading.Lock()
        self._busy = False

    @property
    def targets(self) -> List[Target]:
        with self._lock:
            return list(self._targets)

    def set_targets(self, targets: Sequence[Target]) -> None:
        with self._lock:
            self._targets = list(targets)

    def snap(self, x: float, y: float) -> Optional[Target]:
        return best_target(x, y, self.targets, self.radius_px)

    def refresh_now(
        self,
        window=None,
        desktop: Tuple[int, int] = (0, 0),
        scale: float = 1.0,
    ) -> None:
        """Read the accessibility tree and cache its controls. Blocking."""
        if self.adapter is None:
            return
        try:
            controls = self.adapter.get_controls(window)
            self.set_targets(build_targets(controls, desktop[0], desktop[1], scale))
            self.last_error = ""
        except Exception as exc:  # unavailable adapter, closed window, ...
            self.last_error = str(exc)
            self.set_targets([])

    def refresh_async(
        self,
        window=None,
        desktop: Tuple[int, int] = (0, 0),
        scale: float = 1.0,
    ) -> None:
        """Refresh in the background; a slow tree never blocks the pointer."""
        if self.adapter is None or self._busy:
            return
        self._busy = True

        def work() -> None:
            com_ready = False
            try:
                try:
                    import pythoncom  # type: ignore

                    pythoncom.CoInitialize()
                    com_ready = True
                except Exception:
                    pass
                self.refresh_now(window, desktop, scale)
            finally:
                if com_ready:
                    try:
                        import pythoncom  # type: ignore

                        pythoncom.CoUninitialize()
                    except Exception:
                        pass
                self._busy = False

        threading.Thread(target=work, daemon=True).start()

    def clear(self) -> None:
        self.set_targets([])

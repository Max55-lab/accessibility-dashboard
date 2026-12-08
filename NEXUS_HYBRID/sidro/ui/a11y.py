"""Accessible names for the controls a screen reader lands on.

A keyboard user hears only the control's name and role, so an unnamed slider is
"slider, 20" and an unnamed list is "list". Names live in one table here so the
audit helper (and its test) can prove no focusable control was forgotten.

Page scroll areas and tile buttons name themselves where they are built.
"""

from __future__ import annotations

from typing import List

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

# Window attribute -> the name NVDA should read for it.
NAMES: dict[str, str] = {
    # Hands-free input
    "dwell_slider": "Click for me: seconds of hovering before the click",
    "jitter_slider": "Click for me: how much the pointer may shake before it counts as movement",
    "key_size_slider": "Big keyboard: key size",
    "scan_slider": "One-key scanning: seconds on each choice",
    "scan_columns": "One-key scanning: choices per row",
    "phrase_name": "New phrase: words shown on the button",
    "phrase_text": "New phrase: text it types",
    "phrase_remove_combo": "Phrase to remove",
    "voice_len_slider": "Voice command: seconds recorded before transcribing",
    "voice_progress": "Voice command: recording progress",
    "gaze_port_edit": "Eye or head tracker: port to listen on",
    "camera_gain_slider": "Head tracker: how far the pointer moves for a head movement",
    "camera_smoothing_slider": "Head tracker: how much the pointer is smoothed",
    "camera_dead_zone_slider": "Head tracker: how much the pointer ignores small movements",
    # Read aloud
    "rate_slider": "Read aloud: speaking speed",
    "read_view": "Text being read aloud, read only",
    # Display & comfort
    "profile_combo": "Accessibility profile",
    "os_guide": "Guides and tool hints for",
    # Apps & windows
    "apps_search": "Filter installed apps by name",
    "apps_list": "Installed apps",
    "window_list": "Open windows",
    # Web & browsing
    "fav_name": "Saved site: name, optional",
    "fav_url": "Saved site: address",
    "favourites_list": "My saved sites",
    # External tools
    "tools_list": "Optional tools on this computer",
    "tool_detail": "Selected tool, read only",
    "tool_output": "Tool output, read only",
    # Tutorial & help
    "help_text": "Tutorial, read only",
    "log_view": "Log of what has happened, read only",
    "selftest_view": "Self-test result, read only",
    "credits_list": "Credits and acknowledgements",
    "credit_detail": "Selected credit, read only",
}


def apply_names(win) -> int:
    """Name every control in the table that this window actually built."""
    applied = 0
    for attribute, name in NAMES.items():
        widget = getattr(win, attribute, None)
        if widget is not None:
            widget.setAccessibleName(name)
            applied += 1
    return applied


def accessible_name(widget: QWidget) -> str:
    """What Qt hands the screen reader: an explicit name, else its own text."""
    name = (widget.accessibleName() or "").strip()
    if name:
        return name
    for attribute in ("text", "placeholderText", "windowTitle", "toolTip"):
        getter = getattr(widget, attribute, None)
        if not callable(getter):
            continue
        try:
            value = str(getter() or "").strip()
        except TypeError:
            continue
        if value:
            return value
    return ""


def unnamed_focusables(root: QWidget) -> List[QWidget]:
    """Focusable widgets under ``root`` that a screen reader could not name."""
    found: List[QWidget] = []
    for widget in root.findChildren(QWidget):
        if widget.focusPolicy() == Qt.FocusPolicy.NoFocus or not widget.isEnabled():
            continue
        if not widget.isVisibleTo(root):
            continue  # combo boxes keep hidden popup views
        if not accessible_name(widget):
            found.append(widget)
    return found

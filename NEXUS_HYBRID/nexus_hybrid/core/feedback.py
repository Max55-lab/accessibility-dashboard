"""Short, local sound cues so an action is heard and not only seen.

Uses the operating system's own beep, so there is no audio file to ship, no
network call and nothing to install. Sound is optional and can be switched off
in Display & comfort.
"""

from __future__ import annotations

from PyQt6.QtWidgets import QApplication

# cue name -> how many beeps (the system beep has no pitch control)
CUES = {"on": 2, "off": 2, "click": 1, "choose": 1, "error": 3, "done": 2}


class Feedback:
    """Non-speech audio feedback for helper state changes."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = bool(enabled)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)

    def cue(self, name: str = "click") -> None:
        """Beep for a cue name; silently does nothing when sound is off."""
        if not self.enabled:
            return
        if QApplication.instance() is None:
            return
        for _ in range(max(1, int(CUES.get(name, 1)))):
            QApplication.beep()

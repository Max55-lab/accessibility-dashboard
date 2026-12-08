"""Sound cues and screen-reader announcements for helper events."""

from __future__ import annotations

try:  # Qt exposes accessibility events; keep working if a build lacks them.
    from PyQt6.QtGui import QAccessible, QAccessibleEvent
except Exception:  # pragma: no cover - very old Qt builds
    QAccessible = None
    QAccessibleEvent = None


class FeedbackMixin:
    """Hear what happened: a short cue plus an accessible announcement."""

    def _cue(self, name: str = "click") -> None:
        self.feedback.cue(name)

    def _announce(self, text: str, cue: str = "") -> None:
        """Say it to a screen reader (an Accessibility alert on the banner)."""
        text = " ".join(str(text or "").split())
        if not text:
            return
        banner = getattr(self, "banner", None)
        if banner is not None:
            banner.setAccessibleName(text)
            banner.setAccessibleDescription(text)
            self._alert(banner)
        # Screen readers get the alert above; self-voice speaks the same words
        # through NVDA or the local voice for people who are not running one.
        announcer = getattr(self, "announcer", None)
        if announcer is not None:
            try:
                announcer.announce(text)
            except Exception:
                pass
        self.bus.publish("announce", {"text": text})
        if cue:
            self._cue(cue)

    def _alert(self, widget) -> None:
        if QAccessible is None or QAccessibleEvent is None:
            return
        try:
            QAccessible.updateAccessibility(QAccessibleEvent(widget, QAccessible.Event.Alert))
        except Exception:
            pass

"""The banner, the safety line and the helper-activity indicator."""

from __future__ import annotations


class StatusMixin:
    """The banner, the safety line and the helper-activity indicator."""
    def _refresh_status(self) -> None:
        if self.adapter is None:
            self.platform_label.setText("Unsupported system")
        else:
            ok, _msg = self.adapter.availability()
            self.platform_label.setText(f"{self.adapter.platform_name}\n{'ready' if ok else 'needs setup'}")
        self._update_safety_status()

    def _any_helper_active(self) -> bool:
        return bool(
            self.dwell_on
            or self.gaze.running
            or getattr(self, "camera_tracker", None) is not None and self.camera_tracker.running
            or (self.scan is not None and self.scan.isVisible())
            or (self.keyboard is not None and self.keyboard.isVisible())
            or (self.recorder is not None and self.recorder.recording)
        )

    def _update_banner(self) -> None:
        states = [
            f"Click for me: {'ON' if self.dwell_on else 'off'}",
            f"Gaze bridge: {'ON' if self.gaze.running else 'off'}",
            f"Keyboard: {'open' if self.keyboard and self.keyboard.isVisible() else 'closed'}",
            f"Scanning: {'running' if self.scan and self.scan.isVisible() else 'stopped'}",
            f"Clicks: {self._clicks}",
        ]
        speech = "voice ready" if self.speech.available else "voice unavailable"
        keys = (
            "F6 read / F7 scan / F8 keyboard / F9 stop / F10 voice"
            if self.chk_hotkeys.isChecked()
            else "global keys off"
        )
        self.banner.setText("   |   ".join(states) + f"\n{speech}   |   {keys}")
        self.activity.set_active(self._any_helper_active())

    def _update_safety_status(self) -> None:
        self.safety_status.setText(
            f"Panic lock: {'ON' if self.guard.locked else 'off'}  |  "
            f"dry run: {'ON' if self.guard.dry_run else 'off'}"
        )
        self._update_banner()

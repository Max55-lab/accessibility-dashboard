"""First-run onboarding wizard.

An accessibility tool that requires reading the source code to get started has
already failed its users.  This short wizard explains the minimum safe path:
start the bridges, calibrate once, try one input method, learn the panic key.
"""

from __future__ import annotations

from typing import Any, List, Optional

from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

STEPS: List[str] = [
    (
        "Welcome\n\n"
        "This dashboard does not replace your assistive tools — it coordinates them. "
        "Every module can be started and stopped independently."
    ),
    (
        "1 — Discover applications\n\n"
        "Start Application Bridge. It scans the operating system (Start Menu / registry, "
        "/Applications, or .desktop files) and shows every program you already own. "
        "Say 'osveži aplikacije' to rescan at any time."
    ),
    (
        "2 — Drive any application\n\n"
        "Start App Controls. It reads the control tree of the active window. "
        "Say 'klikni <ime kontrolе>' or pick a control from the list — the action is sent "
        "to that application, not to the dashboard."
    ),
    (
        "3 — Choose your input\n\n"
        "Eye Tracking: calibrate 5 points, then dwell 900 ms to click.\n"
        "Voice Control: set a Vosk model, then use the spoken commands.\n"
        "Switch Access: press Space to scan, press again to select.\n"
        "They can be combined — look at a control and simply say 'klikni'."
    ),
    (
        "4 — Stay safe\n\n"
        "Destructive actions ask for confirmation. Alt+Z undoes the last action from any "
        "module. Alt+Shift+X is the emergency stop: it locks all input immediately. "
        "You can also find it as a red button on the Overview page."
    ),
    (
        "5 — Privacy & consent\n\n"
        "The camera and microphone stay off until you explicitly allow them below. "
        "Both devices show a visible indicator while active. Recordings, profiles and "
        "logs are saved only on this computer and can be deleted from the Privacy page. "
        "All processing is offline; nothing is uploaded."
    ),
]


class OnboardingDialog(QDialog):
    """Five short, skippable pages shown only on first run."""

    def __init__(self, bus: Optional[Any] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.bus = bus
        self.setWindowTitle("Accessibility Dashboard — first steps")
        self.setMinimumWidth(520)
        self._index = 0

        root = QVBoxLayout(self)
        self.progress = QLabel("")
        self.progress.setObjectName("panelDescription")
        root.addWidget(self.progress)
        self.body = QLabel("")
        self.body.setWordWrap(True)
        root.addWidget(self.body, 1)

        self.camera_check = QCheckBox("I allow the camera for eye tracking")
        self.microphone_check = QCheckBox("I allow the microphone for voice control")
        self.camera_check.setVisible(False)
        self.microphone_check.setVisible(False)
        self.camera_check.toggled.connect(
            lambda checked: self.bus and self.bus.publish(
                "privacy.consent", {"kind": "camera", "granted": checked}
            )
        )
        self.microphone_check.toggled.connect(
            lambda checked: self.bus and self.bus.publish(
                "privacy.consent", {"kind": "microphone", "granted": checked}
            )
        )
        root.addWidget(self.camera_check)
        root.addWidget(self.microphone_check)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Back
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.Next
        )
        self.back = self.buttons.button(QDialogButtonBox.StandardButton.Back)
        self.next = self.buttons.button(QDialogButtonBox.StandardButton.Next)
        self.buttons.accepted.connect(self.accept)  # type: ignore[attr-defined]
        self.buttons.rejected.connect(self.reject)
        self.back.clicked.connect(self._previous)
        self.next.clicked.connect(self._next_clicked)
        root.addWidget(self.buttons)
        self._render()
        from .accessibility import apply_accessibility

        apply_accessibility(self)

    def _render(self) -> None:
        self.progress.setText(f"Step {self._index + 1} of {len(STEPS)}")
        self.body.setText(STEPS[self._index])
        consent_page = self._index == len(STEPS) - 1
        self.camera_check.setVisible(consent_page)
        self.microphone_check.setVisible(consent_page)
        self.back.setEnabled(self._index > 0)
        self.next.setText("Finish" if consent_page else "Next")

    def _next_clicked(self) -> None:
        if self._index >= len(STEPS) - 1:
            super().accept()
            return
        self._index += 1
        self._render()

    def _previous(self) -> None:
        if self._index > 0:
            self._index -= 1
            self._render()

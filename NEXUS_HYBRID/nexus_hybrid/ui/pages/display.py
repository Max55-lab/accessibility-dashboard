"""Display & comfort page: profile, target system, colours and saved settings."""

from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel

from nexus_hybrid.core.profiles import PROFILES
from nexus_hybrid.ui.widgets import action_button, hint, page

OS_GUIDES = ["Automatic", "Windows", "macOS", "Linux"]


def build_display_page(win):
    scroll, layout = page(
        "Display & comfort",
        "Large targets, calm colours, one consistent layout. Settings stay on this computer.",
    )
    layout.addWidget(QLabel("Accessibility profile"))
    win.profile_combo = QComboBox()
    win.profile_combo.addItems(list(PROFILES.keys()))
    win.profile_combo.currentTextChanged.connect(win.apply_profile)
    layout.addWidget(win.profile_combo)

    guide_row = QHBoxLayout()
    guide_row.addWidget(QLabel("Guides and tool hints for"))
    win.os_guide = QComboBox()
    win.os_guide.addItems(OS_GUIDES)
    win.os_guide.currentTextChanged.connect(win._on_os_guide_changed)
    guide_row.addWidget(win.os_guide)
    guide_row.addStretch(1)
    layout.addLayout(guide_row)
    hint(layout, "Automatic uses the system this app is running on. Changing it only changes the guidance and tool list.")

    win.chk_large = QCheckBox("Larger text everywhere")
    win.chk_contrast = QCheckBox("High contrast")
    win.chk_quiet = QCheckBox("Calm colours (low stimulation)")
    win.chk_dyslexic = QCheckBox("Dyslexia-friendly font (OpenDyslexic if installed)")
    win.chk_motion = QCheckBox("Reduce animation")
    win.chk_sound = QCheckBox("Sound cues when a helper turns on, off or clicks")
    win.chk_dry_run = QCheckBox(
        "Dry run: show what would happen without clicking or typing in other apps"
    )
    win.chk_top = QCheckBox("Keep this window on top")
    for w in [
        win.chk_large,
        win.chk_contrast,
        win.chk_quiet,
        win.chk_dyslexic,
        win.chk_motion,
        win.chk_sound,
        win.chk_dry_run,
        win.chk_top,
    ]:
        w.stateChanged.connect(win._on_display_changed)
        layout.addWidget(w)

    layout.addWidget(action_button("Save settings", win.save_settings, True, 54))
    layout.addWidget(
        action_button("Reset dwell, scanning, keyboard and voice speed to defaults", win.reset_timings)
    )
    win.path_label = QLabel("")
    win.path_label.setObjectName("Muted")
    win.path_label.setWordWrap(True)
    layout.addWidget(win.path_label)
    layout.addStretch(1)
    return scroll

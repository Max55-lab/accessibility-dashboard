"""Display & comfort page: profile, target system, colours and saved settings."""

from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel

from sidro.core.bcs import LANGUAGE_CHOICES
from sidro.core.profiles import PROFILES
from sidro.ui.widgets import action_button, hint, page, section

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

    language_row = QHBoxLayout()
    language_row.addWidget(QLabel("Language for phrases and voice"))
    win.language_combo = QComboBox()
    win.language_combo.setAccessibleName("Language for phrases and voice")
    win.language_combo.addItems(LANGUAGE_CHOICES)
    win.language_combo.currentTextChanged.connect(win._on_language_changed)
    language_row.addWidget(win.language_combo)
    language_row.addStretch(1)
    layout.addLayout(language_row)
    win.language_status = QLabel("")
    win.language_status.setObjectName("Muted")
    win.language_status.setWordWrap(True)
    layout.addWidget(win.language_status)
    win.chk_bcs_interface = QCheckBox("Translate the menu and page headings to BCS")
    win.chk_bcs_interface.toggled.connect(win._on_bcs_interface_toggled)
    layout.addWidget(win.chk_bcs_interface)
    hint(
        layout,
        "BCS adds Bosnian / Croatian / Serbian phrases and a BCS system voice when one is "
        "installed. Voice commands are understood in both languages all the time. "
        "The menu translation is separate: leave it off to keep the menu in English.",
    )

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

    section(layout, "Spoken interface (for blind and low-vision users)")
    win.chk_self_voice = QCheckBox(
        "Speak the interface out loud (works without a screen reader)"
    )
    win.chk_speak_focus = QCheckBox("Say each control when it gets keyboard focus")
    win.chk_autostart = QCheckBox("Start SIDRO when I sign in")
    win.chk_tray = QCheckBox(
        "Keep running in the notification area when I close the window (global keys stay on)"
    )
    win.chk_self_voice.stateChanged.connect(win._on_self_voice_toggled)
    win.chk_speak_focus.stateChanged.connect(win._on_speak_focus_toggled)
    win.chk_autostart.stateChanged.connect(win._on_autostart_toggled)
    win.chk_tray.stateChanged.connect(win._on_tray_toggled)
    for w in [win.chk_self_voice, win.chk_speak_focus, win.chk_autostart, win.chk_tray]:
        layout.addWidget(w)
    win.voice_route_label = QLabel("")
    win.voice_route_label.setObjectName("Muted")
    win.voice_route_label.setWordWrap(True)
    layout.addWidget(win.voice_route_label)
    layout.addWidget(action_button("Speak a test sentence", win.test_speech))
    hint(
        layout,
        "Press F1 at any time to hear the keys and what this app can do. "
        "F2 describes the page you are on and reads its controls. "
        "If NVDA is running, SIDRO speaks through NVDA and never talks over it; "
        "otherwise it uses the local voice shown above.",
    )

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

"""Tutorial & help page: walkthrough, safety controls, log and credits."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QTextEdit

from nexus_hybrid.core.credits import CREDITS
from nexus_hybrid.ui.widgets import action_button, hint, page, section


def tutorial_text() -> str:
    return (
        "START IN 60 SECONDS\n"
        "1. Press 'Click for me' on Start here. Hover over a button anywhere and hold still.\n"
        "   A ring fills next to the pointer, then the click happens. Move away to cancel.\n"
        "   Press F9 (or Stop everything) the moment anything goes wrong.\n\n"
        "2. Press 'Big keyboard'. Huge keys; whatever you press is typed into the app you\n"
        "   were using, because the keyboard never steals focus. Drag it by its title bar.\n\n"
        "3. Press 'Navigation keys'. It sits on top of any app and sends Tab, Enter, Space,\n"
        "   Escape and arrows to it. This is how you move through programs that are hard to click.\n\n"
        "4. Press 'Use one key'. A full-screen grid walks itself. Space or Enter picks the\n"
        "   highlighted tile, arrow keys move by hand, Escape cancels. One switch is enough.\n"
        "   Choose 'Scan the app in front' and the same grid offers the buttons of the app you\n"
        "   were last in (Word, a browser), so Space can press Save or Back without a mouse.\n\n"
        "5. Press 'Voice command' (needs a speech engine - see External tools). Say\n"
        "   'open firefox', 'read this', 'click', 'scroll down', 'tab', 'type hello', or 'stop'.\n\n"
        "6. Eye or head tracker: press 'Start gaze bridge', then point your tracker's software\n"
        "   at 127.0.0.1:8777 and send {\"x\":0.5,\"y\":0.4} lines. With Click for me on, looking\n"
        "   at a spot and waiting clicks it.\n\n"
        "7. Apps & windows lists everything installed and everything open. Double-click to open\n"
        "   an app; 'Switch to selected window' jumps to a window. 'Read this list aloud'\n"
        "   speaks it for blind and low-vision users.\n\n"
        "8. Read aloud speaks copied text with the system voice; Display & comfort has profiles\n"
        "   and colours; External tools shows what optional helpers are installed.\n\n"
        "WHAT THIS APP IS NOT\n"
        "It is not a full screen reader. For complete screen reading and Braille use NVDA\n"
        "(Windows), VoiceOver (macOS) or Orca (Linux) - this app works alongside them.\n"
        "It does not use your webcam for eye tracking; it connects to a tracker program.\n"
        "It cannot read apps that refuse to expose their controls to the system.\n"
        "Everything stays on this computer: no account, no telemetry, no cloud speech."
    )


def build_help_page(win):
    scroll, layout = page(
        "Tutorial & help",
        "A short walkthrough, honest limits, and the open-source work behind this app.",
    )
    win.help_text = QTextEdit()
    win.help_text.setReadOnly(True)
    win.help_text.setPlainText(tutorial_text())
    layout.addWidget(win.help_text, 3)

    section(layout, "Safety, panic lock and log")
    win.safety_status = QLabel()
    win.safety_status.setObjectName("Banner")
    win.safety_status.setWordWrap(True)
    layout.addWidget(win.safety_status)
    safety_row = QHBoxLayout()
    safety_row.addWidget(action_button("Panic lock on/off", win.toggle_lock))
    safety_row.addWidget(action_button("Clear log", win._clear_log))
    layout.addLayout(safety_row)
    win.log_view = QTextEdit()
    win.log_view.setReadOnly(True)
    win.log_view.setMaximumHeight(130)
    layout.addWidget(win.log_view)

    section(layout, "Self-test")
    layout.addWidget(action_button("Run self-test", win.run_self_test, True))
    win.selftest_view = QTextEdit()
    win.selftest_view.setReadOnly(True)
    win.selftest_view.setMaximumHeight(150)
    win.selftest_view.setPlaceholderText("What this computer is ready for appears here.")
    layout.addWidget(win.selftest_view)
    hint(
        layout,
        "Checks the voice, the pointer, the accessibility adapter, the microphone and the optional speech "
        "engine. It only looks; nothing is installed, started or sent.",
    )

    section(layout, "Credits / acknowledgements")
    win.credits_list = QListWidget()
    win.credits_list.setMaximumHeight(110)
    for c in CREDITS:
        item = QListWidgetItem(f"{c['name']}  [{c.get('platforms', '')}]  {c.get('release', '')}".strip())
        item.setData(Qt.ItemDataRole.UserRole, c)
        win.credits_list.addItem(item)
    win.credits_list.currentItemChanged.connect(win._show_credit)
    layout.addWidget(win.credits_list)
    win.credit_detail = QTextEdit()
    win.credit_detail.setReadOnly(True)
    win.credit_detail.setMaximumHeight(110)
    layout.addWidget(win.credit_detail)
    if win.credits_list.count():
        win.credits_list.setCurrentRow(0)
    return scroll

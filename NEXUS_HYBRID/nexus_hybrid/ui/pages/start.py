"""Start page: the big tiles that switch one helper on."""

from __future__ import annotations

from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel

from nexus_hybrid.ui.activity import ActivityDots
from nexus_hybrid.ui.widgets import action_button, page, tile


def build_start_page(win):
    scroll, layout = page(
        "Start here",
        "Pick one helper. Everything works on a normal laptop - no extra hardware needed.",
    )
    top = QHBoxLayout()
    win.banner = QLabel()
    win.banner.setObjectName("Banner")
    win.banner.setWordWrap(True)
    win.activity = ActivityDots()
    top.addWidget(win.banner, 1)
    top.addWidget(win.activity)
    layout.addLayout(top)

    grid = QGridLayout()
    grid.setSpacing(12)
    items = [
        ("Click for me", "Hover to click, no button press needed.", win.toggle_dwell),
        ("Big keyboard", "Type on huge keys into your current app.", win.open_keyboard),
        ("Use one key", "Walk through big choices with the Space key.", win.start_scanning),
        ("Voice command", "Press, speak, and the app does it.", win.start_voice),
        ("Eye / head tracker", "Let a tracker move the pointer.", win.toggle_gaze),
        ("Navigation keys", "Tab, Enter, arrows sent to any app.", win.open_key_bar),
        ("Read what I copied", "Hear the text you copied.", win.read_clipboard),
        ("Open web browser", "Start browsing the internet.", lambda: win._run_system("browser")),
        ("Open my files", "Browse this computer's files.", lambda: win._run_system("files")),
        ("Browse the web", "Search and open sites in your browser.", lambda: win._goto("web")),
        ("Stop everything", "Turn every helper off now.", win.stop_everything),
    ]
    for i, (title, description, handler) in enumerate(items):
        name = "Danger" if title == "Stop everything" else "Tile"
        grid.addWidget(tile(title, description, handler, name), i // 2, i % 2)
    layout.addLayout(grid)

    row = QHBoxLayout()
    row.addWidget(action_button("New here? Open the tutorial", lambda: win._goto("help"), True))
    row.addWidget(action_button("Find apps on this computer", lambda: win._goto("apps")))
    layout.addLayout(row)
    layout.addStretch(1)
    return scroll

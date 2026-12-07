"""Apps & windows page: installed programs and open windows."""

from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QListWidget

from nexus_hybrid.ui.widgets import action_button, page, section


def build_apps_page(win):
    scroll, layout = page(
        "Apps & windows",
        "Everything installed on this computer and everything already open, in big lists you can hear.",
    )
    section(layout, "Installed apps")
    row = QHBoxLayout()
    win.apps_search = QLineEdit()
    win.apps_search.setPlaceholderText("Filter apps by name...")
    win.apps_search.textChanged.connect(win._filter_apps)
    row.addWidget(win.apps_search, 1)
    row.addWidget(action_button("Rescan", win.refresh_apps))
    layout.addLayout(row)

    win.apps_list = QListWidget()
    win.apps_list.itemDoubleClicked.connect(lambda _: win.open_selected_app())
    layout.addWidget(win.apps_list, 1)

    app_row = QHBoxLayout()
    app_row.addWidget(action_button("Open selected app", win.open_selected_app, True))
    app_row.addWidget(action_button("Read this list aloud", win.read_apps))
    layout.addLayout(app_row)
    win.apps_status = QLabel("")
    win.apps_status.setObjectName("Muted")
    layout.addWidget(win.apps_status)

    section(layout, "Open windows")
    row2 = QHBoxLayout()
    row2.addWidget(action_button("Refresh windows", win.refresh_windows))
    row2.addWidget(action_button("Switch to selected window", win.activate_selected_window, True))
    row2.addStretch(1)
    layout.addLayout(row2)
    win.window_list = QListWidget()
    win.window_list.setMaximumHeight(190)
    layout.addWidget(win.window_list)
    win.windows_status = QLabel("")
    win.windows_status.setObjectName("Muted")
    win.windows_status.setWordWrap(True)
    layout.addWidget(win.windows_status)
    return scroll

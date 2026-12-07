from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PAGE_WIDGETS = (
    "banner",
    "activity",
    "dwell_btn",
    "voice_btn",
    "gaze_btn",
    "apps_list",
    "window_list",
    "address_edit",
    "search_edit",
    "favourites_list",
    "read_view",
    "profile_combo",
    "tools_list",
    "help_text",
    "log_view",
    "credits_list",
    "safety_status",
    "selftest_view",
)


def test_all_pages_build_and_are_reachable(tmp_path, monkeypatch):
    import nexus_hybrid.core.profiles as profiles

    settings = tmp_path / "settings.json"
    settings.write_text('{"global_shortcuts": false}', encoding="utf-8")
    monkeypatch.setattr(profiles, "settings_path", lambda: settings)

    from PyQt6.QtWidgets import QApplication, QScrollArea

    from nexus_hybrid.ui.main_window import PAGES, MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        assert win.pages.count() == len(PAGES) == 8
        for name, index in PAGES.items():
            assert isinstance(win.pages.widget(index), QScrollArea), name
            win._goto(name)
            assert win.pages.currentIndex() == index
            assert win.nav_buttons[name].isChecked(), name

        for attr in PAGE_WIDGETS:
            assert getattr(win, attr) is not None, attr

        assert win.help_text.toPlainText().startswith("START IN 60 SECONDS")
        assert win.tools_list.count() > 0
        assert win.profile_combo.count() > 1
        assert win.favourites_list.count() == 0
    finally:
        win.close()
        app.processEvents()

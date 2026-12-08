from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_sentences_split_and_steer():
    from sidro.core.reading import Reader, split_sentences

    text = "First one. Second one! Third?\n\nFourth sentence here."
    assert split_sentences(text) == ["First one.", "Second one!", "Third?", "Fourth sentence here."]

    reader = Reader(text)
    assert reader.total == 4
    assert reader.current_sentence() == "First one."
    assert reader.next_sentence() == "Second one!"
    assert reader.previous_sentence() == "First one."
    reader.next_sentence()
    reader.next_sentence()
    reader.next_sentence()
    assert reader.current_sentence() == "Fourth sentence here."
    assert reader.position() == "Sentence 4 of 4"


def test_long_sentence_is_cut_into_readable_pieces():
    from sidro.core.reading import split_sentences

    chunks = split_sentences("word " * 200, max_chars=60)
    assert len(chunks) > 1
    assert all(len(chunk) <= 60 for chunk in chunks)


def test_phrase_board_lists_and_applies_custom_phrases():
    from sidro.core.phrases import DEFAULT_PHRASES, clean_phrase, phrase_labels, phrase_text

    assert clean_phrase("  I   need   water ") == "I need water"
    custom = {"I need water": "Please bring water"}
    labels = phrase_labels(custom)
    assert labels[: len(DEFAULT_PHRASES)] == list(DEFAULT_PHRASES)
    assert "I need water" in labels
    assert phrase_text("I need water", custom) == "Please bring water"
    assert phrase_text("Yes", None) == "Yes"
    assert phrase_text("Other", {"Yes": "Yep"}) == "Other"
    assert phrase_labels({"yes": "Yep"}).count("Yes") == 1


def test_custom_voice_phrase_and_confirmation():
    from sidro.core.voice import needs_confirmation, parse_command

    custom = {"I need water": "Please bring me some water"}
    intent = parse_command("I need water", custom)
    assert intent.action == "type"
    assert intent.argument == "Please bring me some water"

    # A built-in emergency phrase must never be shadowed by a custom one.
    assert parse_command("stop", {"Stop": "do not stop"}).action == "stop_all"

    assert needs_confirmation(parse_command("lock"))
    assert not needs_confirmation(parse_command("stop"))
    assert not needs_confirmation(parse_command("read this"))


def test_dwell_gestures_are_unique():
    from sidro.core.dwell import DWELL_GESTURES

    assert "right click" in DWELL_GESTURES
    assert "drag" in DWELL_GESTURES
    assert len(set(DWELL_GESTURES)) == len(DWELL_GESTURES)


def test_web_address_and_search_helpers():
    from sidro.core.web import address_url, search_url

    assert address_url("bbc.co.uk") == "https://bbc.co.uk"
    assert address_url("https://example.com/page?q=1") == "https://example.com/page?q=1"
    assert address_url("  bbc.co.uk  ") == "https://bbc.co.uk"
    assert address_url("bus timetable") == ""
    assert address_url("") == ""

    url = search_url("bus timetable near me")
    assert url.startswith("https://duckduckgo.com/?q=")
    assert "bus+timetable+near+me" in url
    assert search_url("   ") == ""


def test_reading_page_move_does_not_announce(tmp_path, monkeypatch):
    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    said = []
    win._announce = lambda text, cue="": said.append(text)
    try:
        win._goto("read")
        assert said == ["Read aloud page."]
        said.clear()
        win._goto("read", announce=False)
        assert said == []
    finally:
        win.close()
        app.processEvents()


def test_reading_the_clipboard_does_not_announce_a_page(tmp_path, monkeypatch):
    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    said = []
    win._announce = lambda text, cue="": said.append(text)
    try:
        from PyQt6.QtWidgets import QApplication

        QApplication.clipboard().setText("First sentence. Second sentence.")
        win.read_clipboard()
        assert win.pages.currentIndex() == 4  # the Read aloud page moved into place
        assert all("page" not in text.lower() for text in said)
        assert win.read_position.text() == "Sentence 1 of 2"
    finally:
        win.close()
        app.processEvents()


def test_dwell_ignores_its_own_synthetic_click():
    """A gesture's own click comes back through the listener and must not re-arm."""
    import time as _time

    from sidro.core.dwell import DwellEngine
    from sidro.ui.mixins.dwell import DwellMixin

    class Fake(DwellMixin):
        pass

    fake = Fake()
    fake.dwell_on = True
    fake.dwell = DwellEngine(seconds=1.0)
    fake.dwell.update(10, 10)
    assert fake.dwell._anchor == (10, 10)

    fake._suppress_click_until = _time.monotonic() + 30
    fake._on_real_click(10, 10)
    assert fake.dwell._anchor == (10, 10)  # ignored: our own gesture

    fake._suppress_click_until = 0.0
    fake._on_real_click(10, 10)
    assert fake.dwell._anchor is None  # a real click still cancels the hover


def test_diagnostics_report():
    from sidro.core.diagnostics import Check, all_ok, format_report

    checks = [Check("A", True, "fine"), Check("B", False, "broken")]
    report = format_report(checks)
    assert "[OK] A: fine" in report
    assert "[--] B: broken" in report
    assert "1 of 2 checks passed." in report
    assert not all_ok(checks)
    assert all_ok([Check("C", True, "ok")])


def test_virtual_desktop_covers_every_monitor():
    from sidro.core.gaze import virtual_desktop

    assert virtual_desktop([(0, 0, 1920, 1080)]) == (0, 0, 1920, 1080)
    assert virtual_desktop([(0, 0, 1920, 1080), (1920, 0, 1280, 1024)]) == (0, 0, 3200, 1080)
    assert virtual_desktop([(-1280, 0, 1280, 1024), (0, 0, 1920, 1080)]) == (-1280, 0, 3200, 1080)
    assert virtual_desktop([]) == (0, 0, 1, 1)


def test_single_instance_lock(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QApplication

    import sidro.core.single_instance as single

    app = QApplication.instance() or QApplication([])
    assert app is not None
    monkeypatch.setattr(single, "settings_path", lambda: tmp_path / "settings.json")

    first = single.acquire_instance_lock()
    assert first is not None
    assert single.acquire_instance_lock() is None
    first.unlock()


def _make_window(tmp_path, monkeypatch, settings_json: str):
    import sidro.core.profiles as profiles
    from PyQt6.QtWidgets import QApplication

    from sidro.ui.main_window import MainWindow

    settings = tmp_path / "settings.json"
    settings.write_text(settings_json, encoding="utf-8")
    monkeypatch.setattr(profiles, "settings_path", lambda: settings)

    app = QApplication.instance() or QApplication([])
    return app, MainWindow()


def test_phrase_board_gesture_and_self_test_are_wired(tmp_path, monkeypatch):
    app, win = _make_window(
        tmp_path,
        monkeypatch,
        '{"global_shortcuts": false, "custom_phrases": {"I need water": "Water please"}}',
    )
    try:
        assert win.phrase_layout.count() >= 10
        assert win.dwell_gesture_combo.count() >= 6
        assert win.dwell_gesture_combo.currentText() == "left click"
        assert win.chk_sound.isChecked() is True
        removable = [win.phrase_remove_combo.itemText(i) for i in range(win.phrase_remove_combo.count())]
        assert "I need water" in removable
        assert win.read_position.text() == "Nothing loaded yet."

        win.run_self_test()
        report = win.selftest_view.toPlainText()
        assert "SIDRO self-test" in report
        assert "checks passed." in report
    finally:
        win.close()
        app.processEvents()


def test_safe_mode_ignores_saved_settings(tmp_path, monkeypatch):
    import sidro.core.profiles as profiles
    from PyQt6.QtWidgets import QApplication

    from sidro.ui.main_window import MainWindow as Window

    settings = tmp_path / "settings.json"
    settings.write_text(
        '{"global_shortcuts": true, "large_text": true, "dwell_seconds": 3.0}', encoding="utf-8"
    )
    monkeypatch.setattr(profiles, "settings_path", lambda: settings)

    app = QApplication.instance() or QApplication([])
    win = Window(safe_mode=True)
    try:
        assert win.safe_mode is True
        assert win.chk_large.isChecked() is False
        assert win.chk_hotkeys.isChecked() is False
        assert win.dwell.seconds == 1.2
    finally:
        win.close()
        app.processEvents()


def test_failed_screen_scan_clears_stale_text(tmp_path, monkeypatch):
    """A scan that finds nothing must not leave the previous text readable."""
    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    win._announce = lambda text, cue="": None
    try:
        from PyQt6.QtGui import QPixmap

        from sidro.platforms.base import WindowRef

        win.read_view.setPlainText("Old screen text. It must not be read again.")
        win._load_reading("Old screen text. It must not be read again.")
        assert win.reader.total == 2

        import sidro.ui.mixins.reading as reading

        win.ocr_windows = [WindowRef("Report - Word", 1, 0, 11)]
        win.ocr_window_combo.addItem("Report - Word")
        win.ocr_window_combo.setCurrentIndex(0)
        if win.adapter is not None:
            win.adapter.can_capture_window = True
        win._grab_window = lambda window: QPixmap(320, 240)
        monkeypatch.setattr("sidro.core.ocr.resolve_tesseract", lambda: "C:/fake/tesseract.exe")
        monkeypatch.setattr(
            "sidro.core.ocr.ocr_text", lambda *a, **k: (0, "")
        )
        win.read_screen()

        assert win.read_view.toPlainText() == ""
        assert win.reader.total == 0
        assert win.reader.current_sentence() == ""
        message = win.read_position.text().lower()
        assert "recognised" in message or "tesseract" in message
    finally:
        win.close()
        app.processEvents()


def test_window_ocr_reads_only_the_picked_window(tmp_path, monkeypatch):
    """OCR photographs the chosen window; SIDRO's own windows are never offered."""
    import os as _os

    from PyQt6.QtGui import QPixmap

    from sidro.platforms.base import WindowRef

    class FakeAdapter:
        platform_name = "Fake"
        can_capture_window = True

        def list_windows(self):
            return [
                WindowRef("SIDRO - use this computer with less effort", 1, _os.getpid(), 1),
                WindowRef("Voice commands", 2, _os.getpid(), 2),
                WindowRef("Personal notes - Word", 3, 999999, 333),
            ]

        def activate_window(self, window):
            pass

        def window_rect(self, window):
            return None

    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    win._announce = lambda text, cue="": None
    win.adapter = FakeAdapter()
    try:
        windows = win.refresh_ocr_windows()
        assert [w.title for w in windows] == ["Personal notes - Word"]
        assert win.ocr_window_combo.currentText() == "Personal notes - Word"

        grabbed = []

        def grab(window):
            grabbed.append(window.title)
            return QPixmap(400, 300)

        win._grab_window = grab
        import sidro.ui.mixins.reading as reading

        monkeypatch.setattr("sidro.core.ocr.resolve_tesseract", lambda: "C:/fake/tesseract.exe")
        monkeypatch.setattr(
            "sidro.core.ocr.ocr_text",
            lambda *a, **k: (0, "Quarterly numbers are up. Second sentence follows."),
        )
        win.read_screen()

        assert grabbed == ["Personal notes - Word"]
        assert win.reader.total == 2
        assert win.read_view.toPlainText().startswith("Quarterly numbers")
    finally:
        win.close()
        app.processEvents()


def test_every_focusable_control_has_a_name(tmp_path, monkeypatch):
    """A keyboard user must never land on a control a screen reader cannot name."""
    from sidro.ui.a11y import accessible_name, unnamed_focusables
    from sidro.ui.pages import PAGE_BUILDERS

    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    try:
        for key, label, _build in PAGE_BUILDERS:
            win._goto(key, announce=False)
            app.processEvents()
            page = win.pages.currentWidget()
            missing = [w.__class__.__name__ for w in unnamed_focusables(page)]
            assert missing == [], (key, missing)
            assert accessible_name(page) == f"{label} page"

        for name, button in win.nav_buttons.items():
            assert button.accessibleName().startswith("Go to the "), name
        assert win.nav_buttons["start"].accessibleName() == "Go to the Start here page"
    finally:
        win.close()
        app.processEvents()


def test_scan_tiles_are_named_and_take_keyboard_focus(tmp_path, monkeypatch):
    """NVDA reads the highlighted scan choice, so the tile must hold the focus."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    win._announce = lambda text, cue="": None
    try:
        win.start_scanning()
        overlay = win.scan
        assert overlay is not None
        first = overlay._buttons[0]
        assert first.focusPolicy() != Qt.FocusPolicy.NoFocus
        assert first.accessibleName().startswith(overlay.actions[0].label)
        # Tab must move the scan, not the focus, or NVDA and the grid disagree.
        assert first.focusNextPrevChild(True) is False

        overlay.model.advance()
        overlay._highlight()
        deadline = time.time() + 2
        while time.time() < deadline and overlay.focusWidget() is not overlay._buttons[1]:
            app.processEvents()
            QTest.qWait(20)
        assert overlay.focusWidget() is overlay._buttons[1]
        assert overlay._buttons[1].accessibleName().startswith(overlay.actions[1].label)
    finally:
        if win.scan is not None:
            win.scan.stop()
        win.close()
        app.processEvents()


def test_scan_decides_on_key_press_not_key_release():
    """A slow switch press must not land on whatever tile scanning reached next."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    from sidro.ui.scan_overlay import ScanAction, ScanOverlay

    app = QApplication.instance() or QApplication([])
    overlay = ScanOverlay([ScanAction("a", "A"), ScanAction("b", "B")])
    chosen = []
    overlay.chosen.connect(chosen.append)
    try:
        overlay.start(interval_ms=100000, columns=2)
        QTest.keyPress(overlay._buttons[0], Qt.Key.Key_Space)  # no release yet
        assert chosen == ["a"]
    finally:
        overlay.stop()


def test_f10_twice_leaves_one_command_grid(tmp_path, monkeypatch):
    """The local shortcut and the global key both fire; a second grid would stick."""
    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    win._announce = lambda text, cue="": None
    try:
        win.open_voice_keypad()
        first = win.command_scan
        assert first is not None
        win.open_voice_keypad()
        assert win.command_scan is first  # reused, not stacked

        win.start_scanning()
        assert win.command_scan is None  # one full-screen grid at a time
        assert win.scan is not None
        overlay = win.scan
        win.start_scanning()
        assert win.scan is overlay
    finally:
        if win.scan is not None:
            win.scan.stop()
        if win.command_scan is not None:
            win.command_scan.stop()
        win.close()
        app.processEvents()


def test_ampersand_is_shown_in_buttons(tmp_path, monkeypatch):
    """"&" is a mnemonic in button text: "Tutorial & help" lost its ampersand."""
    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    win._announce = lambda text, cue="": None
    try:
        keypad = [
            win.voice_keypad.itemAt(index).widget() for index in range(win.voice_keypad.count())
        ]
        help_button = next(b for b in keypad if b.accessibleName() == "Tutorial & help")
        assert help_button.text() == "Tutorial && help"

        win.open_voice_keypad()
        overlay = win.command_scan
        tile = next(b for b in overlay._buttons if b.accessibleName() == "Tutorial & help")
        assert tile.text() == "Tutorial && help"
    finally:
        if win.command_scan is not None:
            win.command_scan.stop()
        win.close()
        app.processEvents()


def test_control_scan_actions_are_bounded_and_readable():
    from sidro.platforms.base import AccessibleControl
    from sidro.ui.mixins.scanning import ACTION_ROLES, CONTROL_LIMIT, control_scan_actions

    assert "Button" in ACTION_ROLES
    assert "Pane" not in ACTION_ROLES

    controls = [AccessibleControl("Long   name " + "x" * 60, "Button", None)]
    controls += [AccessibleControl("", "CheckBox", None) for _ in range(CONTROL_LIMIT)]
    actions = control_scan_actions(controls)
    assert len(actions) == CONTROL_LIMIT
    assert actions[0].key == "ctl:0"
    assert actions[0].label.endswith("...")
    assert "  " not in actions[0].label
    assert actions[1].label == "CheckBox"  # a nameless control still has a label
    assert control_scan_actions(controls, limit=2)[1].key == "ctl:1"


def test_one_key_scanning_presses_another_apps_buttons(tmp_path, monkeypatch):
    """Scanning must reach Word's own controls, not only SIDRO's ten actions."""
    from PyQt6.QtTest import QTest

    from sidro.platforms.base import AccessibleControl, WindowRef

    class FakeAdapter:
        platform_name = "Fake UIA"
        scans_front_controls = True

        def __init__(self):
            self.pressed = []
            self.activated_windows = []
            self.reads = 0

        def availability(self):
            return True, "ready"

        def front_window(self):
            return WindowRef(title="Document1 - Word", handle=4242)

        def get_controls(self, window=None):
            assert window is not None and window.title.endswith("Word")
            self.reads += 1
            if self.reads == 1:
                # Like a Chromium app: only window chrome until the tree wakes up.
                return [AccessibleControl("Minimize", "Button", object())]
            return [
                AccessibleControl("Save", "Button", object()),
                AccessibleControl("Zoom level", "ComboBox", object()),
                AccessibleControl("Orphan pane", "Pane", object()),
                AccessibleControl("Grayed out", "Button", object(), enabled=False),
            ]

        def activate(self, control):
            self.pressed.append(control.label)

        def activate_window(self, window):
            self.activated_windows.append(window.title)

        def remember_foreground(self):
            pass

    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    said = []
    win._announce = lambda text, cue="": said.append(text)
    fake = FakeAdapter()
    win.adapter = fake
    try:
        win.scan_front_app()
        assert win.scan is not None
        labels = [a.label for a in win.scan.actions]
        assert "Save" in labels and "Zoom level" in labels
        assert "Orphan pane" not in labels  # containers are not pressable
        assert "Grayed out" not in labels  # a disabled control is a dead end
        assert win.scan.actions[-1].key == "sidro_scan"
        assert win.scan.actions[0].hint == "Button"
        assert "Word" in win.scan.heading.text()
        assert fake.reads == 2  # a thin first read is repeated, not trusted

        win._on_scan_chosen("ctl:1")
        deadline = time.time() + 5
        while time.time() < deadline and fake.pressed != ["Zoom level"]:
            app.processEvents()
            QTest.qWait(50)
        assert fake.pressed == ["Zoom level"]
        assert fake.activated_windows == ["Document1 - Word"]
        assert any("Pressed Zoom level" in text for text in said)
    finally:
        win.close()
        app.processEvents()


def test_voice_keypad_and_fallback_self_test(tmp_path, monkeypatch):
    from sidro.core.voice import VOICE_KEYPAD, parse_command

    assert len(VOICE_KEYPAD) >= 10
    for label, phrase in VOICE_KEYPAD:
        assert label
        assert parse_command(phrase).action != "unknown", phrase

    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    try:
        assert win.voice_keypad.count() == len(VOICE_KEYPAD)
        said = []
        win._announce = lambda text, cue="": said.append(text)
        win.run_voice_phrase("help")
        assert win.nav_buttons["help"].isChecked()
        assert win.voice_status.text() == "Command: help"
    finally:
        win.close()
        app.processEvents()

    from sidro.core import diagnostics

    monkeypatch.setattr(diagnostics, "available_backends", lambda: [])
    checks = diagnostics.run_checks()
    entry = next(c for c in checks if c.name == "Voice commands")
    assert entry.ok
    assert "keypad" in entry.detail


def test_switching_language_rebuilds_the_phrase_board_and_the_keypad(tmp_path, monkeypatch):
    app, win = _make_window(tmp_path, monkeypatch, '{"global_shortcuts": false}')
    win.speech.speak = lambda text: None
    win._announce = lambda text, cue="": None
    try:
        win._on_language_changed("Bosnian / Croatian / Serbian (BCS)")
        phrases = [
            win.phrase_layout.itemAt(i).widget().text()
            for i in range(win.phrase_layout.count())
            if win.phrase_layout.itemAt(i).widget() is not None
        ]
        assert "Da" in phrases and "Yes" not in phrases
        keypad = [
            win.voice_keypad.itemAt(i).widget().accessibleName()
            for i in range(win.voice_keypad.count())
            if win.voice_keypad.itemAt(i).widget() is not None
        ]
        assert "Klikni" in keypad
        assert "BCS is on" in win.language_status.text()
        assert win.store.data["language"].startswith("Bosnian")
    finally:
        win.close()
        app.processEvents()

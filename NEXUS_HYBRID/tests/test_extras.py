from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_sentences_split_and_steer():
    from nexus_hybrid.core.reading import Reader, split_sentences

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
    from nexus_hybrid.core.reading import split_sentences

    chunks = split_sentences("word " * 200, max_chars=60)
    assert len(chunks) > 1
    assert all(len(chunk) <= 60 for chunk in chunks)


def test_phrase_board_lists_and_applies_custom_phrases():
    from nexus_hybrid.core.phrases import DEFAULT_PHRASES, clean_phrase, phrase_labels, phrase_text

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
    from nexus_hybrid.core.voice import needs_confirmation, parse_command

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
    from nexus_hybrid.core.dwell import DWELL_GESTURES

    assert "right click" in DWELL_GESTURES
    assert "drag" in DWELL_GESTURES
    assert len(set(DWELL_GESTURES)) == len(DWELL_GESTURES)


def test_web_address_and_search_helpers():
    from nexus_hybrid.core.web import address_url, search_url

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

    from nexus_hybrid.core.dwell import DwellEngine
    from nexus_hybrid.ui.mixins.dwell import DwellMixin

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
    from nexus_hybrid.core.diagnostics import Check, all_ok, format_report

    checks = [Check("A", True, "fine"), Check("B", False, "broken")]
    report = format_report(checks)
    assert "[OK] A: fine" in report
    assert "[--] B: broken" in report
    assert "1 of 2 checks passed." in report
    assert not all_ok(checks)
    assert all_ok([Check("C", True, "ok")])


def test_virtual_desktop_covers_every_monitor():
    from nexus_hybrid.core.gaze import virtual_desktop

    assert virtual_desktop([(0, 0, 1920, 1080)]) == (0, 0, 1920, 1080)
    assert virtual_desktop([(0, 0, 1920, 1080), (1920, 0, 1280, 1024)]) == (0, 0, 3200, 1080)
    assert virtual_desktop([(-1280, 0, 1280, 1024), (0, 0, 1920, 1080)]) == (-1280, 0, 3200, 1080)
    assert virtual_desktop([]) == (0, 0, 1, 1)


def test_single_instance_lock(tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QApplication

    import nexus_hybrid.core.single_instance as single

    app = QApplication.instance() or QApplication([])
    assert app is not None
    monkeypatch.setattr(single, "settings_path", lambda: tmp_path / "settings.json")

    first = single.acquire_instance_lock()
    assert first is not None
    assert single.acquire_instance_lock() is None
    first.unlock()


def _make_window(tmp_path, monkeypatch, settings_json: str):
    import nexus_hybrid.core.profiles as profiles
    from PyQt6.QtWidgets import QApplication

    from nexus_hybrid.ui.main_window import MainWindow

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
        assert "NEXUS HYBRID self-test" in report
        assert "checks passed." in report
    finally:
        win.close()
        app.processEvents()


def test_safe_mode_ignores_saved_settings(tmp_path, monkeypatch):
    import nexus_hybrid.core.profiles as profiles
    from PyQt6.QtWidgets import QApplication

    from nexus_hybrid.ui.main_window import MainWindow as Window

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
        win.read_view.setPlainText("Old screen text. It must not be read again.")
        win._load_reading("Old screen text. It must not be read again.")
        assert win.reader.total == 2

        import nexus_hybrid.ui.mixins.reading as reading

        monkeypatch.setattr(reading.shutil, "which", lambda name: "C:/fake/tesseract.exe")
        monkeypatch.setattr(
            "nexus_hybrid.core.integrations.run_command", lambda *a, **k: (0, "")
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


def test_voice_keypad_and_fallback_self_test(tmp_path, monkeypatch):
    from nexus_hybrid.core.voice import VOICE_KEYPAD, parse_command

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

    from nexus_hybrid.core import diagnostics

    monkeypatch.setattr(diagnostics, "available_backends", lambda: [])
    checks = diagnostics.run_checks()
    entry = next(c for c in checks if c.name == "Voice commands")
    assert entry.ok
    assert "keypad" in entry.detail

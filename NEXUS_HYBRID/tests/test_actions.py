from __future__ import annotations

from sidro.core.actions import SafetyGuard
from sidro.ui.pointer_assist import PointerAssist


def test_guard_starts_unlocked_and_live():
    guard = SafetyGuard()
    assert guard.locked is False
    assert guard.dry_run is False


def test_dry_run_suppresses_click_keys_typing_and_scroll():
    pointer = PointerAssist()
    pointer.dry_run = True
    for ok, msg in (
        pointer.click(),
        pointer.send_key("tab"),
        pointer.type_text("hello"),
        pointer.scroll("down"),
        pointer.move_to(10, 10),
    ):
        assert ok is True, msg
        assert "Dry run" in msg


def test_live_pointer_reports_missing_tracking():
    pointer = PointerAssist()
    ok, msg = pointer.click()
    assert ok is False
    assert "not running" in msg.lower()


def test_journal_records_and_reports_the_newest_action():
    guard = SafetyGuard()
    guard.record("Open app", "Firefox")
    record = guard.last()
    assert record is not None
    assert record.label == "Open app"
    assert "Firefox" in record.describe()


def test_journal_undo_runs_the_callback_and_removes_the_record():
    guard = SafetyGuard()
    guard.record("Switch window", "Editor", lambda: (True, "Returned to the browser."))
    record, message = guard.undo_last()
    assert record is not None
    assert message == "Returned to the browser."
    assert guard.last() is None


def test_journal_undo_keeps_a_failed_record_for_a_retry():
    guard = SafetyGuard()
    guard.record("Switch window", "Editor", lambda: (False, "Permission denied."))
    record, message = guard.undo_last()
    assert record is not None
    assert message == "Permission denied."
    assert guard.last() is record


def test_journal_undo_without_anything_undoable_says_so():
    guard = SafetyGuard()
    guard.record("Click", "at 100, 200")  # a click has no safe inverse
    assert guard.last_undoable() is None
    record, message = guard.undo_last()
    assert record is None
    assert "nothing to undo" in message.lower()


def test_journal_keeps_only_the_newest_entries():
    guard = SafetyGuard(max_journal=3)
    for index in range(6):
        guard.record("Step", str(index))
    assert len(guard.journal) == 3
    assert guard.last().detail == "5"
    guard.clear_journal()
    assert guard.last() is None

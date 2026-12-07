from __future__ import annotations

from nexus_hybrid.core.actions import SafetyGuard
from nexus_hybrid.ui.pointer_assist import PointerAssist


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

from __future__ import annotations

import pytest

from nexus_hybrid.platforms.base import WindowRef
from nexus_hybrid.platforms.linux import LinuxAdapter, is_task_window
from nexus_hybrid.platforms.macos import MacOSAdapter, visible_window_rows


def test_macos_rows_keep_only_real_windows():
    raw = [
        {"kCGWindowLayer": 0, "kCGWindowName": "Inbox", "kCGWindowOwnerName": "Mail", "kCGWindowOwnerPID": 42},
        {"kCGWindowLayer": 0, "kCGWindowName": "", "kCGWindowOwnerName": "Mail", "kCGWindowOwnerPID": 42},
        {"kCGWindowLayer": 25, "kCGWindowName": "Menubar", "kCGWindowOwnerName": "SystemUIServer", "kCGWindowOwnerPID": 3},
        {"kCGWindowLayer": 0, "kCGWindowName": "Wallpaper", "kCGWindowOwnerName": "Window Server", "kCGWindowOwnerPID": 1},
        {"kCGWindowLayer": 0, "kCGWindowName": "Inbox", "kCGWindowOwnerName": "Mail", "kCGWindowOwnerPID": 42},
        {"kCGWindowLayer": 0, "kCGWindowName": "Untitled", "kCGWindowOwnerName": "TextEdit", "kCGWindowOwnerPID": 99},
        {"kCGWindowLayer": "not-a-number", "kCGWindowName": "Broken", "kCGWindowOwnerName": "X", "kCGWindowOwnerPID": 5},
    ]
    rows = visible_window_rows(raw)

    assert [r["title"] for r in rows] == ["Inbox", "Untitled"]
    assert rows[0]["pid"] == 42 and rows[0]["owner"] == "Mail"
    assert rows[1]["pid"] == 99


def test_macos_adapter_without_frameworks_degrades_cleanly():
    adapter = MacOSAdapter()
    if adapter.Quartz is not None:
        pytest.skip("running on a Mac with PyObjC installed")
    assert adapter.list_windows() == []
    with pytest.raises(RuntimeError):
        adapter.activate_window(WindowRef(title="Inbox", handle=None))


def test_atspi_task_window_roles():
    assert is_task_window("frame", "Firefox")
    assert is_task_window("Dialog", "Save")
    assert is_task_window("window", "Calculator")
    assert not is_task_window("frame", "   ")
    assert not is_task_window("panel", "Something")


def test_linux_adapter_without_atspi_degrades_cleanly():
    adapter = LinuxAdapter()
    if adapter.pyatspi is not None:
        pytest.skip("running on Linux with pyatspi")
    assert adapter.list_windows() == []
    with pytest.raises(RuntimeError):
        adapter.activate_window(WindowRef(title="Firefox", handle=None))

from __future__ import annotations

from nexus_hybrid.core.tools_registry import CATALOG, categories, check, scan


def test_catalog_entries_are_well_formed():
    keys = set()
    for entry in CATALOG:
        assert entry.key not in keys
        keys.add(entry.key)
        assert entry.repo.startswith("https://github.com/")
        assert entry.purpose and entry.helps and entry.category


def test_scan_returns_one_status_per_entry():
    statuses = scan()
    assert len(statuses) == len(CATALOG)
    assert all(s.entry.key for s in statuses)
    assert categories(statuses)


def test_scan_filters_tools_by_system():
    windows = {s.entry.key for s in scan("Windows")}
    macos = {s.entry.key for s in scan("Darwin")}
    linux = {s.entry.key for s in scan("Linux")}

    assert "nvda" in windows and "nvda" not in macos and "nvda" not in linux
    assert "karabiner" in macos and "karabiner" not in windows
    assert "keyd" in linux and "keyd" not in windows
    # Cross-platform and browser-extension tools stay listed everywhere.
    assert "tesseract" in windows and "stylus" in linux


def test_missing_tool_reports_not_found():
    entry = next(e for e in CATALOG if e.key == "tesseract")
    status = check(entry)
    # Either installed on this machine or cleanly reported as missing.
    assert status.available == bool(status.found_path)

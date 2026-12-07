from __future__ import annotations

from nexus_hybrid.core.apps import (
    InstalledApp,
    desktop_exec_argv,
    find_app,
    parse_desktop_entry,
)

ENTRY = """[Desktop Entry]
Type=Application
Name=Firefox
Exec=/usr/bin/firefox %U
NoDisplay=false
"""

HIDDEN = """[Desktop Entry]
Type=Application
Name=Secret Tool
Exec=secret
NoDisplay=true
"""


def test_parses_visible_entry():
    fields = parse_desktop_entry(ENTRY)
    assert fields is not None
    assert fields["Name"] == "Firefox"
    assert fields["Exec"] == "/usr/bin/firefox %U"


def test_hides_nodisplay_entries():
    assert parse_desktop_entry(HIDDEN) is None


def test_exec_argv_strips_field_codes():
    assert desktop_exec_argv("/usr/bin/firefox %U") == ["/usr/bin/firefox"]
    assert desktop_exec_argv("sh -c \"echo %F\" --flag %i") == ["sh", "-c", "echo ", "--flag"]


def test_find_app_prefers_prefix_over_substring():
    apps = [
        InstalledApp("Mozilla Firefox", "/x", "linux-desktop"),
        InstalledApp("Firefox Developer Edition", "/y", "linux-desktop"),
    ]
    assert find_app(apps, "firefox developer").target == "/y"


def test_find_app_by_substring_and_miss():
    apps = [InstalledApp("LibreOffice Writer", "/w", "linux-desktop")]
    assert find_app(apps, "writer").name == "LibreOffice Writer"
    assert find_app(apps, "photoshop") is None

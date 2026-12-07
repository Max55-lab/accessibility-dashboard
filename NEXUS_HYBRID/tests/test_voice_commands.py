from __future__ import annotations

from nexus_hybrid.core.voice import parse_command


def test_stop_phrases():
    assert parse_command("Stop everything").action == "stop_all"
    assert parse_command("  HALT!  ").action == "stop_all"


def test_read_and_click():
    assert parse_command("nexus, please read this").action == "read_clipboard"
    assert parse_command("Click").action == "click"


def test_open_app_keeps_the_name():
    intent = parse_command("Open Firefox")
    assert intent.action == "open_app"
    assert intent.argument == "firefox"


def test_typing_keeps_original_text():
    intent = parse_command("type Hello World")
    assert intent.action == "type"
    assert intent.argument == "Hello World"


def test_navigation_and_scroll():
    assert parse_command("press tab").action == "key"
    assert parse_command("press tab").argument == "tab"
    assert parse_command("back tab").argument == "shift+tab"
    assert parse_command("scroll down").action == "scroll"
    assert parse_command("scroll down").argument == "down"


def test_unknown_and_empty():
    assert parse_command("").action == "unknown"
    assert parse_command("banana").action == "unknown"

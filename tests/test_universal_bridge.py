"""Offline tests for the application-agnostic layers.

No webcam, microphone, display or installed-app scan is required: platform
scanners are exercised with fixture files and everything else is pure Python.
"""

import tempfile
import unittest
from pathlib import Path

from core.action_executor import ActionExecutor
from core.action_history import ActionHistory
from core.config_tools import validate_config
from core.context_profiles import ContextProfiles
from core.event_bus import EventBus
from core.hotkey_manager import HotkeyManager
from core.module_base import ModuleBase
from core.module_manager import ModuleManager
from core.metrics import Metrics
from core.safety import SafetyGuard
from modules.voice_control.commands import default_actions
from modules.app_bridge.discovery import (
    DiscoveredApp,
    load_cache,
    resolve_app,
    save_cache,
    _parse_desktop_file,
)


class DiscoveryTests(unittest.TestCase):
    def test_parse_desktop_file(self):
        with tempfile.TemporaryDirectory() as folder:
            entry = Path(folder) / "writer.desktop"
            entry.write_text(
                "[Desktop Entry]\nName=My Writer\nExec=writer %f\nIcon=writer\n",
                encoding="utf-8",
            )
            app = _parse_desktop_file(entry)
        self.assertIsNotNone(app)
        self.assertEqual(app.name, "My Writer")
        self.assertEqual(app.command, "writer")
        self.assertEqual(app.icon, "writer")
        self.assertEqual(app.source, "desktop-file")

    def test_resolve_app_exact_prefix_substring(self):
        apps = [DiscoveredApp("Firefox", "firefox"), DiscoveredApp("Notepad", "notepad")]
        self.assertEqual(resolve_app("firefox", apps).name, "Firefox")
        self.assertEqual(resolve_app("fire", apps).name, "Firefox")
        self.assertEqual(resolve_app("pad", apps).name, "Notepad")
        self.assertIsNone(resolve_app("photoshop", apps))

    def test_cache_roundtrip(self):
        apps = [DiscoveredApp("Chrome", "chrome", source="registry")]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "apps.json"
            save_cache(path, apps)
            restored = load_cache(path)
        self.assertEqual([app.to_dict() for app in restored], [app.to_dict() for app in apps])


class ActionHistoryTests(unittest.TestCase):
    def test_undo_runs_callback_and_publishes(self):
        bus = EventBus()
        history = ActionHistory(bus)
        events = []
        bus.subscribe("history.changed", lambda topic, payload: events.append(payload))
        calls = []
        history.push("Type text", "voice", "type", undo=lambda: calls.append("undo"))
        result = history.undo()
        self.assertEqual(calls, ["undo"])
        self.assertIn("Undone", result)
        self.assertEqual(history.counts, {"undo": 0, "redo": 1})
        self.assertTrue(events)

    def test_failed_undo_does_not_crash(self):
        bus = EventBus()
        history = ActionHistory(bus)
        errors = []
        bus.subscribe("system.error", lambda topic, payload: errors.append(payload))
        history.push("Broken", undo=lambda: 1 / 0)
        self.assertIn("Undo failed", history.undo())
        self.assertEqual(len(errors), 1)


class SafetyTests(unittest.TestCase):
    def test_destructive_action_requires_confirmation(self):
        bus = EventBus()
        guard = SafetyGuard(bus, {"confirm_destructive": True})
        requests = []
        bus.subscribe("safety.confirm", lambda topic, payload: requests.append(payload))
        self.assertFalse(guard.allow("izbriši sve"))
        self.assertEqual(len(requests), 1)
        self.assertTrue(guard.allow("izbriši sve"))

    def test_emergency_lock_blocks_every_action(self):
        bus = EventBus()
        guard = SafetyGuard(bus, {"confirm_destructive": False})
        guard.lock(True)
        self.assertFalse(guard.allow("klikni"))
        guard.lock(False)
        self.assertTrue(guard.allow("klikni"))


class ExecutorTests(unittest.TestCase):
    def test_dry_run_records_without_pynput(self):
        bus = EventBus()
        history = ActionHistory(bus)
        guard = SafetyGuard(bus, {"confirm_destructive": False})
        executor = ActionExecutor(bus, history, guard, {"dry_run": True, "verify_actions": False})
        result = executor.execute("type", module="voice", text="hello")
        self.assertTrue(result.ok)
        self.assertIn("Dry run", result.detail)
        self.assertEqual(len(history.recent()), 1)

    def test_unsupported_action_returns_clear_failure(self):
        bus = EventBus()
        executor = ActionExecutor(bus, ActionHistory(bus), SafetyGuard(bus), {"dry_run": True})
        self.assertFalse(executor.execute("teleport").ok)

    def test_voice_scroll_maps_to_executor_action(self):
        bus = EventBus()
        executor = ActionExecutor(bus, ActionHistory(bus), SafetyGuard(bus), {"dry_run": True})
        executed = []
        bus.subscribe("action.executed", lambda topic, payload: executed.append(payload))
        actions = default_actions(bus)
        actions["scroll_up"]()
        actions["scroll_down"]()
        self.assertEqual([item["action"] for item in executed], ["scroll", "scroll"])

    def test_confirmation_reexecutes_the_original_action(self):
        bus = EventBus()
        guard = SafetyGuard(bus, {"confirm_destructive": True})
        executor = ActionExecutor(
            bus, ActionHistory(bus), guard, {"dry_run": True, "verify_actions": False}
        )
        executed = []
        bus.subscribe("action.executed", lambda topic, payload: executed.append(payload))

        first = executor.execute("type", module="voice", description="izbriši sve", text="x")
        self.assertFalse(first.ok)  # waiting for confirmation
        bus.publish("safety.confirmed", {})

        self.assertEqual(len(executed), 1)
        self.assertTrue(executed[0]["ok"])
        self.assertEqual(executed[0]["description"], "izbriši sve")


class ConfigAndHotkeyTests(unittest.TestCase):
    def test_duplicate_hotkey_is_reported(self):
        manager = HotkeyManager(EventBus(), {"a": "alt+v", "b": "alt+v"})
        self.assertEqual(len(manager.conflicts()), 1)

    def test_config_validation(self):
        problems = validate_config({
            "hotkeys": {"a": "alt", "b": "alt+v", "c": "alt+v"},
            "general": {"idle_timeout_s": 1},
        })
        self.assertTrue(any("hotkey 'a'" in item for item in problems))
        self.assertTrue(any("conflict" in item for item in problems))
        self.assertTrue(any("idle_timeout_s" in item for item in problems))


class MetricsTests(unittest.TestCase):
    def test_task_and_error_counts(self):
        bus = EventBus()
        metrics = Metrics(bus)
        metrics.start_task("open app")
        bus.publish("voice.command", {"command": "open"})
        bus.publish("action.failed", {"description": "x"})
        record = metrics.finish_task()
        self.assertIsNotNone(record)
        self.assertGreaterEqual(record["seconds"], 0)
        self.assertEqual(metrics.error_count(), 1)
        self.assertIn("voice=1", metrics.report())


def _make_module(module_id: str):
    class Dummy(ModuleBase):
        def start(self):
            return None

        def stop(self):
            return None

        def configure(self, settings):
            self.settings.update(settings)

    Dummy.module_id = module_id
    Dummy.display_name = module_id.title()
    return Dummy


class PluginReloadTests(unittest.TestCase):
    def test_reload_adds_only_new_plugins_and_configures_via_bus(self):
        bus = EventBus()
        first, second = _make_module("first"), _make_module("second")
        manager = ModuleManager(bus, {"first": first})
        added = manager.reload_plugins({"first": first, "second": second})
        self.assertEqual(added, ["second"])
        self.assertEqual(manager.reload_plugins({"first": first, "second": second}), [])
        bus.publish("module.configure", {"module": "first", "settings": {"x": 7}})
        self.assertEqual(manager.get("first").settings["x"], 7)
        manager.shutdown()


class ContextProfileTests(unittest.TestCase):
    def test_profile_applies_on_focus_change(self):
        with tempfile.TemporaryDirectory() as folder:
            bus = EventBus()
            profiles = ContextProfiles(bus, Path(folder) / "profiles.json")
            profiles.profiles["writer"] = {"eye": {"dwell_ms": 400}}
            applied = []
            bus.subscribe("module.configure", lambda topic, payload: applied.append(payload))
            bus.publish("app.focused", {"name": "Writer"})
            self.assertEqual(applied, [{"module": "eye", "settings": {"dwell_ms": 400}}])
            self.assertEqual(profiles.match("My Writer"), "writer")
            profiles.shutdown()


if __name__ == "__main__":
    unittest.main()

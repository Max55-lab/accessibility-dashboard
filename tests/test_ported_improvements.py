"""Tests for ported + hardened capabilities (prototype/spec review).

- core.os_settings.open_accessibility_settings (never raises)
- AccessibilityBackend.availability capability probe
- Linux AT-SPI safe activation + robust walk + active-window scope
- AppControl.resolve ambiguity rejection + len>=2 guard
- SwitchAccess routes through ActionExecutor + emergency lock
- Privacy redaction in audit + safety.confirm
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

from core.audit_log import AuditLog
from core.event_bus import EventBus
from core.os_settings import open_accessibility_settings
from core.redaction import redact, safe_description
from core.services import SERVICES
from modules.app_control.adapter import AppControl
from modules.screen_reader.backends import AccessibilityElement, LinuxATSPIBackend, QtFallbackBackend
from modules.switch_access.adapter import SwitchAccess


class OsSettingsTests(unittest.TestCase):
    def test_returns_tuple_and_never_raises(self) -> None:
        import sys
        from unittest import mock

        # Never actually launch an OS settings app during tests.
        with mock.patch.object(sys, "platform", "win32"), \
             mock.patch("os.startfile", create=True, return_value=None), \
             mock.patch("subprocess.Popen", return_value=None), \
             mock.patch("shutil.which", return_value=None):
            for what in ("general", "narrator", "magnifier", "captions", "speech", "bogus", ""):
                result = open_accessibility_settings(what)
                self.assertIsInstance(result, tuple)
                self.assertEqual(len(result), 2)
                self.assertIsInstance(result[0], bool)
                self.assertIsInstance(result[1], str)

    def test_never_raises_on_backend_error(self) -> None:
        from unittest import mock

        with mock.patch("os.startfile", create=True, side_effect=OSError("nope")), \
             mock.patch("subprocess.Popen", side_effect=OSError("nope")), \
             mock.patch("shutil.which", return_value=None):
            ok, message = open_accessibility_settings("general")
            self.assertIsInstance(ok, bool)
            self.assertIsInstance(message, str)


class AvailabilityTests(unittest.TestCase):
    def test_base_probe_shape(self) -> None:
        ok, msg = QtFallbackBackend().availability()
        self.assertIsInstance(ok, bool)
        self.assertIsInstance(msg, str)


class _FakeAction:
    def __init__(self, names: List[str]) -> None:
        self._names = names
        self.nActions = len(names)
        self.called: List[int] = []

    def getName(self, i: int) -> str:
        return self._names[i]

    def doAction(self, i: int) -> bool:
        self.called.append(i)
        return True


class _FakeHandle:
    def __init__(self, names: List[str]) -> None:
        self._action = _FakeAction(names)
        self.childCount = 0

    def queryAction(self) -> _FakeAction:
        return self._action


class LinuxAtSpiTests(unittest.TestCase):
    def _backend(self) -> LinuxATSPIBackend:
        backend = LinuxATSPIBackend.__new__(LinuxATSPIBackend)
        backend.name = "atspi"
        return backend

    def test_prefers_safe_named_action_not_index_zero(self) -> None:
        backend = self._backend()
        handle = _FakeHandle(["show", "press"])  # index 0 is NOT a safe action
        element = AccessibilityElement("OK", "button", "", (0, 0, 0, 0), handle, "atspi")
        backend.activate(element)
        self.assertEqual(handle._action.called, [1])  # chose "press", not 0

    def test_raises_when_no_safe_action(self) -> None:
        from core.errors import AccessibilityError

        backend = self._backend()
        handle = _FakeHandle(["show", "expand"])  # nothing safe
        element = AccessibilityElement("x", "panel", "", (0, 0, 0, 0), handle, "atspi")
        with self.assertRaises(AccessibilityError):
            backend.activate(element)

    def test_walk_is_cycle_safe_and_bounded(self) -> None:
        backend = self._backend()
        node: Dict[str, Any] = {"childCount": 1}
        child = {"childCount": 1, "parent": node}
        node["child"] = child

        def children_of(obj: Any) -> List[Any]:
            return [obj["child"]] if "child" in obj else []

        backend._children = children_of  # type: ignore[assignment]
        # synthetic cycle a->b->a must not hang
        a: Dict[str, Any] = {}
        b: Dict[str, Any] = {}
        backend._children = lambda obj: [b] if obj is a else [a]  # type: ignore[assignment]
        found = backend._walk(a)
        self.assertLessEqual(len(found), 500)


class ResolveTests(unittest.TestCase):
    def _module(self, labels: List[str]) -> AppControl:
        module = AppControl(EventBus(), {})
        elements = [AccessibilityElement(label, "button", "", (0, 0, 0, 0), None, "qt") for label in labels]
        module.elements = lambda limit=200, _e=elements: list(_e)  # type: ignore[assignment]
        return module

    def test_len_guard(self) -> None:
        self.assertIsNone(self._module(["Save", "Cancel"]).resolve("S"))
        self.assertIsNone(self._module(["Save", "Cancel"]).resolve(""))

    def test_unique_exact_wins(self) -> None:
        found = self._module(["Save", "Save As", "Cancel"]).resolve("save")
        self.assertIsNotNone(found)
        self.assertEqual(found.label, "Save")  # type: ignore[union-attr]

    def test_ambiguous_exact_rejected(self) -> None:
        self.assertIsNone(self._module(["Save", "SAVE", "Cancel"]).resolve("save"))

    def test_ambiguous_substring_rejected(self) -> None:
        self.assertIsNone(self._module(["Save document", "Save copy", "Cancel"]).resolve("save"))

    def test_unique_substring_ok(self) -> None:
        found = self._module(["Save document", "Cancel"]).resolve("document")
        self.assertIsNotNone(found)


class _FakeExecutor:
    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def execute(self, kind: str, **kwargs: Any) -> Any:
        self.calls.append({"kind": kind, **kwargs})

        class _R:
            ok = True

        return _R()


class _FakeGuard:
    def __init__(self, locked: bool = False) -> None:
        self.locked = locked

    def allow(self, description: str, retry: Any = None) -> bool:
        return not self.locked


class SwitchAccessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.bus = EventBus()
        self.module = SwitchAccess(self.bus, {})
        self.executor = _FakeExecutor()
        self._snapshot = dict(SERVICES._services)  # restore global registry after each test
        SERVICES.register("action_executor", self.executor)
        SERVICES.register("safety_guard", _FakeGuard(False))
        self.module.set_targets(
            [{"label": "OK", "element": AccessibilityElement("OK", "button", "", (0, 0, 0, 0), None, "qt")}]
        )

    def tearDown(self) -> None:
        SERVICES._services.clear()
        SERVICES._services.update(self._snapshot)

    def test_select_routes_through_action_executor(self) -> None:
        self.module.select()
        self.assertEqual(len(self.executor.calls), 1)
        call = self.executor.calls[0]
        self.assertEqual(call["kind"], "invoke")
        self.assertEqual(call["module"], "switch")

    def test_emergency_lock_blocks_activation(self) -> None:
        SERVICES.register("safety_guard", _FakeGuard(True))
        self.module.select()
        self.assertEqual(self.executor.calls, [])

    def test_no_executor_does_not_bypass_safety(self) -> None:
        SERVICES.register("action_executor", None)  # type: ignore[arg-type]
        self.module.select()  # must not raise, must not activate
        self.assertEqual(self.executor.calls, [])


class RedactionTests(unittest.TestCase):
    def test_safe_description_scrubs_typed_text(self) -> None:
        self.assertEqual(safe_description("Type izbriši sve"), "Type <redacted>")
        self.assertEqual(safe_description("izbriši sve"), "izbriši sve")

    def test_redact_masks_sensitive_keys_recursively(self) -> None:
        out = redact(
            {
                "params": {"text": "tajna", "ok": True, "nested": {"password": "x", "keep": 1}},
                "command": "open",
            }
        )
        self.assertEqual(out["params"]["text"], "<redacted>")
        self.assertTrue(out["params"]["ok"])
        self.assertEqual(out["params"]["nested"]["password"], "<redacted>")
        self.assertEqual(out["params"]["nested"]["keep"], 1)
        self.assertEqual(out["command"], "open")

    def test_audit_log_persists_no_typed_text_or_transcript(self) -> None:
        bus = EventBus()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            audit = AuditLog(bus, str(path))
            bus.publish(
                "action.executed",
                {"action": "type", "ok": True, "params": {"text": "moja lozinka"}, "module": "voice"},
            )
            bus.publish("voice.command", {"command": "napiši", "text": "moja lozinka"})
            bus.publish("safety.confirm", {"description": "Type moja lozinka", "action": "confirm_or_cancel"})
            audit.shutdown()
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("moja lozinka", raw)
            self.assertNotIn("lozinka", raw)
            self.assertIn("<redacted>", raw)
            lines = [json.loads(line) for line in raw.splitlines()]
            self.assertEqual(len(lines), 3)


class EmergencyCancelTests(unittest.TestCase):
    def test_routine_cancel_sets_flag(self) -> None:
        from core.routines import RoutineManager

        manager = RoutineManager(EventBus())
        manager.cancel()
        self.assertTrue(manager._cancelled.is_set())


class ConsentRevocationTests(unittest.TestCase):
    def test_revoked_consent_stops_dependent_module(self) -> None:
        from core.privacy import PrivacyManager

        bus = EventBus()
        snapshot = dict(SERVICES._services)
        stopped: List[str] = []

        class _Mgr:
            def stop_module(self, module_id: str) -> bool:
                stopped.append(module_id)
                return True

        try:
            SERVICES.register("modules", _Mgr())
            privacy = PrivacyManager(bus, {"general": {"consent_camera": True}})
            self.assertFalse(privacy.needs_consent("camera"))
            privacy.grant("camera", False)
            self.assertTrue(privacy.needs_consent("camera"))
            self.assertIn("eye", stopped)
            self.assertFalse(privacy.active["camera"])
        finally:
            SERVICES._services.clear()
            SERVICES._services.update(snapshot)

    def test_granting_consent_does_not_start_module(self) -> None:
        from core.privacy import PrivacyManager

        bus = EventBus()
        snapshot = dict(SERVICES._services)
        started: List[str] = []

        class _Mgr:
            def stop_module(self, module_id: str) -> bool:
                return True

            def start_module(self, module_id: str) -> bool:
                started.append(module_id)
                return True

        try:
            SERVICES.register("modules", _Mgr())
            privacy = PrivacyManager(bus, {"general": {}})
            privacy.grant("microphone", True)
            self.assertEqual(started, [])  # never auto-starts
        finally:
            SERVICES._services.clear()
            SERVICES._services.update(snapshot)


class LastKnownGoodConfigTests(unittest.TestCase):
    def test_invalid_json_uses_backup_then_defaults(self) -> None:
        import main as app_main

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            good = json.dumps({"general": {"language": "en", "dry_run": True}})
            cfg.write_text(good, encoding="utf-8")
            cfg.with_suffix(".json.bak").write_text(good, encoding="utf-8")
            cfg.write_text("{ this is not json", encoding="utf-8")
            loaded = app_main.load_config(cfg)
            self.assertEqual(loaded["general"]["language"], "en")  # from .bak

            # no backup at all -> safe defaults, never half-applied junk
            cfg.with_suffix(".json.bak").unlink()
            cfg.write_text("{ broken", encoding="utf-8")
            loaded2 = app_main.load_config(cfg)
            self.assertEqual(loaded2["general"]["language"], app_main.DEFAULT_CONFIG["general"]["language"])

    def test_save_config_writes_backup(self) -> None:
        import main as app_main

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            cfg.write_text(json.dumps({"general": {"language": "bs-BA"}}), encoding="utf-8")
            app_main.save_config(cfg, {"general": {"language": "en"}})
            self.assertTrue(cfg.with_suffix(".json.bak").exists())
            self.assertIn("bs-BA", cfg.with_suffix(".json.bak").read_text(encoding="utf-8"))
            self.assertIn("en", cfg.read_text(encoding="utf-8"))

    def test_utf8_bom_config_is_accepted(self) -> None:
        import main as app_main

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.json"
            # Windows editors (Notepad, some PowerShell versions) add a BOM.
            cfg.write_text(
                json.dumps({"general": {"language": "en"}}), encoding="utf-8-sig"
            )
            loaded = app_main.load_config(cfg)
            self.assertEqual(loaded["general"]["language"], "en")


if __name__ == "__main__":
    unittest.main()

"""Offline tests for per-person profiles on a shared computer."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.config_tools import export_bundle, import_bundle, read_bundle_users
from core.event_bus import EventBus
from core.services import SERVICES
from core.user_profiles import UserProfiles


class FakeModule:
    def __init__(self, **settings: Any) -> None:
        self.settings = dict(settings)
        self.settings["enabled"] = False

    def effective_settings(self) -> Dict[str, Any]:
        return dict(self.settings)


class FakeContext:
    current_app = "Word"

    def apply(self, app_name: str) -> str:
        self.applied = app_name
        return app_name


class UserProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tempfile.TemporaryDirectory()
        self.path = Path(self.root.name) / "user_profiles.json"
        self.bus = EventBus()
        self.events: Dict[str, List[Any]] = {}
        for topic in ("user.list", "user.state", "module.configure", "module.start", "reader.say"):
            self.events[topic] = []
            self.bus.subscribe(
                topic,
                lambda t, payload, bucket=self.events[topic]: bucket.append(payload),
            )
        self.modules = {"eye": FakeModule(dwell_time_ms=900), "reader": FakeModule(rate=140)}
        self.previous_modules = SERVICES.get("modules")
        self.previous_context = SERVICES.get("context_profiles")
        SERVICES.register("modules", self.modules)
        self.context = FakeContext()
        SERVICES.register("context_profiles", self.context)
        self.service = UserProfiles(self.bus, str(self.path))

    def tearDown(self) -> None:
        self.service.shutdown()
        SERVICES.register("modules", self.previous_modules or {})
        SERVICES.register("context_profiles", self.previous_context)
        self.bus.clear()
        self.root.cleanup()

    def test_snapshot_and_switch_restore_settings_without_starting_modules(self) -> None:
        key = self.service.snapshot("Ana")
        self.assertEqual(key, "ana")
        self.assertTrue(self.path.exists())
        self.assertEqual(len(self.events["user.list"]), 2)  # init + snapshot

        self.modules["eye"].settings["dwell_time_ms"] = 400
        self.assertTrue(self.service.switch("ana"))
        configured = {item["module"]: item["settings"] for item in self.events["module.configure"]}
        self.assertEqual(configured["eye"]["dwell_time_ms"], 900)
        self.assertEqual(configured["reader"]["rate"], 140)
        self.assertEqual(self.events["module.start"], [])
        self.assertEqual(self.context.applied, "Word")
        self.assertEqual(self.events["user.state"][-1]["name"], "Ana")
        self.assertIn("Profile Ana active.", [item["text"] for item in self.events["reader.say"]])

    def test_active_person_survives_reload_and_unknown_name_is_rejected(self) -> None:
        self.service.snapshot("Marko")
        self.service.switch("marko")
        self.service.shutdown()
        reloaded = UserProfiles(self.bus, str(self.path))
        self.assertEqual(reloaded.active, "marko")
        self.assertEqual(reloaded.names(), ["Marko"])
        self.assertFalse(reloaded.switch("ne postoji"))
        reloaded.shutdown()
        # tearDown would double-shutdown the first instance; harmless but keep it clean.
        self.service.shutdown = lambda: None  # type: ignore[assignment]

    def test_delete_and_clear_remove_data(self) -> None:
        self.service.snapshot("Ana")
        self.service.snapshot("Ivan")
        self.assertTrue(self.service.delete("ana"))
        self.assertEqual(self.service.names(), ["Ivan"])
        self.service.clear()
        self.assertEqual(self.service.names(), [])
        self.assertEqual(self.service.active, "")
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["users"], {})

    def test_bundle_roundtrip_includes_people_and_app_profiles(self) -> None:
        self.service.snapshot("Ana")
        target = Path(self.root.name) / "bundle.json"
        export_bundle(target, {"general": {}}, {"word": {"eye": {"rate": 1}}}, self.service.users)
        config, context_profiles = import_bundle(target)
        self.assertEqual(config, {"general": {}})
        self.assertEqual(context_profiles["word"]["eye"]["rate"], 1)
        users = read_bundle_users(target)
        self.assertEqual(users["ana"]["name"], "Ana")
        self.service.clear()
        self.assertEqual(self.service.load_bundle({"users": users}), 1)
        self.assertEqual(self.service.names(), ["Ana"])


class PrivacyPanelUserTests(unittest.TestCase):
    def setUp(self) -> None:
        from PyQt6.QtWidgets import QApplication

        from ui.extended_panels import PrivacyPanel

        self.app = QApplication.instance() or QApplication([])
        self.bus = EventBus()
        self.published: List[Dict[str, Any]] = []
        self.bus.subscribe(
            "user.switch", lambda topic, payload: self.published.append(dict(payload))
        )
        self.bus.subscribe("user.save", lambda topic, payload: self.published.append(dict(payload)))
        self.panel = PrivacyPanel(self.bus, {}, {})

    def tearDown(self) -> None:
        self.panel.close()
        self.bus.clear()

    def test_picker_shows_saved_people_and_publishes_switch(self) -> None:
        self.panel.set_users(
            {
                "users": [{"id": "ana", "name": "Ana"}, {"id": "ivan", "name": "Ivan"}],
                "active": "ana",
            }
        )
        self.assertEqual(self.panel.user_combo.count(), 2)
        self.assertEqual(self.panel.user_combo.currentText(), "Ana")
        self.assertIn("Ana", self.panel.user_status.text())
        self.panel._switch_user()
        self.assertEqual(self.published[-1], {"name": "ana"})

    def test_save_uses_typed_name_or_selected_person(self) -> None:
        self.panel.set_users({"users": [{"id": "ana", "name": "Ana"}], "active": "ana"})
        self.panel._save_user()
        self.assertEqual(self.published[-1], {"name": "Ana"})
        self.panel.user_name.setText("Novi korisnik")
        self.panel._save_user()
        self.assertEqual(self.published[-1], {"name": "Novi korisnik"})


if __name__ == "__main__":
    unittest.main()

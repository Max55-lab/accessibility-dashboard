"""Offline tests for the dashboard's own keyboard/screen-reader accessibility.

No camera, microphone or native accessibility API is involved: the suite runs
against a headless Qt platform and plain widgets.
"""

from __future__ import annotations

import json
import os
import unittest
from typing import Any, Dict, List

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QLineEdit,
    QPushButton,
    QWidget,
)

from core.event_bus import EventBus
from core.hotkey_manager import HotkeyManager
from core.module_manager import ModuleManager
from main import DEFAULT_CONFIG
from modules.registry import factories_from_specs, discover_specs
from ui.accessibility import apply_accessibility, focus_first_control, focusable_widgets
from ui.event_bridge import QtEventBridge
from ui.main_window import MainWindow
from ui.settings_dialog import SettingsDialog


class AccessibilityHelperTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = QApplication.instance() or QApplication([])

    def test_form_rows_get_names_buddies_and_tab_order(self) -> None:
        root = QWidget()
        form = QFormLayout(root)
        first = QLineEdit()
        second = QCheckBox("Enabled")
        form.addRow("Model path", first)
        form.addRow("", second)

        named = apply_accessibility(root)

        self.assertEqual(first.accessibleName(), "Model path")
        self.assertEqual(second.accessibleName(), "Enabled")
        label = form.labelForField(first)
        self.assertIsNotNone(label)
        self.assertEqual(label.buddy(), first)
        self.assertGreaterEqual(named, 2)
        root.close()

    def test_buttons_are_named_and_focusable(self) -> None:
        root = QWidget()
        button = QPushButton("Run routine")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        root.setLayout(QFormLayout())
        root.layout().addWidget(button)  # type: ignore[attr-defined]

        apply_accessibility(root)

        self.assertEqual(button.accessibleName(), "Run routine")
        self.assertEqual(button.focusPolicy(), Qt.FocusPolicy.StrongFocus)
        self.assertTrue(focus_first_control(root))
        self.assertIn(button, focusable_widgets(root))
        root.close()

    def test_apply_is_idempotent_and_keeps_explicit_names(self) -> None:
        root = QWidget()
        form = QFormLayout(root)
        field = QLineEdit()
        field.setAccessibleName("My own name")
        form.addRow("Ignore this label", field)

        apply_accessibility(root)
        self.assertEqual(field.accessibleName(), "My own name")
        apply_accessibility(root)
        self.assertEqual(field.accessibleName(), "My own name")
        root.close()

    def test_settings_dialog_names_hotkey_fields(self) -> None:
        dialog = SettingsDialog(DEFAULT_CONFIG["hotkeys"], DEFAULT_CONFIG["general"])
        self.assertEqual(set(dialog.values()), set(DEFAULT_CONFIG["hotkeys"]))
        self.assertTrue(any(field.accessibleName() for field in dialog._fields.values()))
        self.assertTrue(all(
            field.focusPolicy() != Qt.FocusPolicy.NoFocus for field in dialog._fields.values()
        ))
        dialog.close()


class WindowAccessibilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = QApplication.instance() or QApplication([])
        self.bus = EventBus()
        self.config = json.loads(json.dumps(DEFAULT_CONFIG))
        ModuleManager.config_for = staticmethod(
            lambda module_id: self.config["modules"].setdefault(module_id, {})
        )
        self.manager = ModuleManager(self.bus, factories_from_specs(discover_specs()))
        self.hotkeys = HotkeyManager(self.bus, self.config["hotkeys"])
        self.bridge = QtEventBridge(self.bus)
        self.said: List[Dict[str, Any]] = []
        self.bus.subscribe(
            "reader.say",
            lambda topic, payload: self.said.append(payload if isinstance(payload, dict) else {}),
        )
        self.window = MainWindow(
            self.bus, self.manager, self.hotkeys, self.config, self.bridge, lambda: None, {}
        )

    def tearDown(self) -> None:
        self.bridge.close()
        self.hotkeys.stop()
        self.manager.shutdown()
        self.window.close()
        self.bus.clear()

    def test_every_page_has_an_accessible_name(self) -> None:
        for index in range(self.window.pages.count()):
            page = self.window.pages.widget(index)
            self.assertIsNotNone(page)
            self.assertTrue(page.accessibleName())
            self.assertGreaterEqual(page.focusPolicy(), Qt.FocusPolicy.StrongFocus)
        self.assertEqual(self.window.nav.accessibleName(), "Page navigation")
        self.assertIn("#ffcc66", self.window.styleSheet())

    def test_page_change_announces_and_moves_focus(self) -> None:
        self.window._show_page(7)  # Overview + 6 modules → History is page 8
        self.assertEqual(self.window.pages.currentIndex(), 7)
        self.assertTrue(any("History" in item.get("text", "") for item in self.said))

    def test_alt_shortcuts_select_pages_without_global_hotkeys(self) -> None:
        self.assertGreaterEqual(len(self.window._page_shortcuts), 20)
        # List order is Alt+0, Alt+1, Alt+2, Alt+3 … then the Alt+Shift block.
        self.window._page_shortcuts[3].activated.emit()  # Alt+3 → page index 2
        self.assertEqual(self.window.pages.currentIndex(), 2)
        self.window._page_shortcuts[11].activated.emit()  # Alt+Shift+1 → page index 10
        self.assertEqual(self.window.pages.currentIndex(), 10)

    def test_focus_mode_suppresses_page_announcements(self) -> None:
        class Helper:
            focus_mode = True

        self.window.services["help"] = Helper()
        self.said.clear()
        self.window._show_page(3)
        self.assertEqual(self.said, [])
        self.assertEqual(self.window.pages.currentIndex(), 3)

    def test_adaptive_display_preferences_apply_and_roll_back(self) -> None:
        self.bus.publish(
            "ui.preferences",
            {
                "settings": {"ui_scale_percent": 125, "reduced_motion": True},
                "rollback_id": "test-rollback",
            },
        )
        self.assertEqual(self.config["general"]["ui_scale_percent"], 125)
        self.assertTrue(self.config["general"]["reduced_motion"])

        self.bus.publish("ui.preferences.rollback", {"rollback_id": "test-rollback"})
        self.assertEqual(self.config["general"]["ui_scale_percent"], 100)
        self.assertFalse(self.config["general"]["reduced_motion"])


if __name__ == "__main__":
    unittest.main()

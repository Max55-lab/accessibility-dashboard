"""Offline tests for the visual routine step editor (no JSON typing needed)."""

from __future__ import annotations

import os
import unittest
from typing import Any, Dict, List

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from core.event_bus import EventBus
from ui.extended_panels import RoutineStepEditor, RoutinesPanel, describe_step


class DescribeStepTests(unittest.TestCase):
    def test_all_step_kinds_have_readable_labels(self) -> None:
        samples: List[Dict[str, Any]] = [
            {"kind": "module", "action": "start", "module": "reader"},
            {"kind": "profile", "app": "Word"},
            {"kind": "task", "name": "prijava"},
            {"kind": "app", "action": "focus", "target": "Chrome"},
            {"kind": "say", "text": "Dobro jutro."},
            {"kind": "action", "action": "click", "description": "Save button"},
            {"kind": "bus", "topic": "module.stop"},
            {"kind": "delay", "seconds": 2.5},
        ]
        texts = [describe_step(step) for step in samples]
        self.assertIn("reader", texts[0])
        self.assertIn("Word", texts[1])
        self.assertIn("prijava", texts[2])
        self.assertIn("Chrome", texts[3])
        self.assertIn("Dobro jutro.", texts[4])
        self.assertIn("Save button", texts[5])
        self.assertIn("module.stop", texts[6])
        self.assertIn("2.5 s", texts[7])


class RoutineStepEditorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = QApplication.instance() or QApplication([])

    def test_module_form_round_trip(self) -> None:
        editor = RoutineStepEditor()
        editor.set_step({"kind": "module", "action": "start", "module": "voice"})
        self.assertEqual(
            editor.step(), {"kind": "module", "action": "start", "module": "voice"}
        )
        editor.close()

    def test_json_arguments_are_parsed_and_validated(self) -> None:
        editor = RoutineStepEditor()
        editor.set_step({"kind": "action", "action": "click", "description": "Save", "kwargs": {"x": 2}})
        step = editor.step()
        self.assertEqual(step["kwargs"], {"x": 2})
        editor._fields["kwargs"].setPlainText("{not json}")
        with self.assertRaises(ValueError):
            editor.step()
        editor.close()

    def test_changing_kind_rebuilds_form_and_emits_change(self) -> None:
        editor = RoutineStepEditor()
        seen: List[int] = []
        editor.changed.connect(lambda: seen.append(1))
        editor.kind.setCurrentText("delay")
        self.assertIn("seconds", editor._fields)
        self.assertEqual(editor.step(), {"kind": "delay", "seconds": 0.0})
        self.assertTrue(seen)
        seen.clear()
        editor._fields["seconds"].setValue(3.0)
        self.assertTrue(seen, "spin box edits must refresh the live preview")
        # Newly created fields must be named for screen readers as well.
        self.assertTrue(editor._fields["seconds"].accessibleName())
        editor.close()


class RoutinesPanelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = QApplication.instance() or QApplication([])
        self.bus = EventBus()
        self.saved = self.bus.subscribe("routine.save", self._on_save)
        self.definition: Dict[str, Any] = {}
        self.panel = RoutinesPanel(self.bus, {})

    def tearDown(self) -> None:
        self.saved()
        self.panel.close()
        self.bus.clear()

    def _on_save(self, topic: str, payload: Any) -> None:
        self.definition = dict(payload.get("routine", {}) or {})

    def test_steps_are_shown_with_readable_labels(self) -> None:
        self.panel._set_steps(
            [
                {"kind": "module", "action": "start", "module": "reader"},
                {"kind": "say", "text": "Dobro jutro."},
            ]
        )
        self.assertEqual(self.panel.steps_list.count(), 2)
        self.assertIn("reader", self.panel.steps_list.item(0).text())
        self.assertIn("Dobro jutro.", self.panel.steps_list.item(1).text())
        self.assertIn("Dobro jutro.", self.panel.steps_editor.toPlainText())

    def test_add_update_reorder_and_remove(self) -> None:
        self.panel._set_steps([])
        self.panel.name_input.setText("jutro")
        self.panel.step_editor.set_step(
            {"kind": "module", "action": "start", "module": "reader"}
        )
        self.panel._add_step()
        self.panel.step_editor.set_step({"kind": "say", "text": "Dobro jutro."})
        self.panel._add_step()
        self.assertEqual(self.panel.steps_list.count(), 2)
        self.assertEqual(
            [item.text() for item in [self.panel.steps_list.item(i) for i in range(2)]],
            ["Start module: reader", "Say: Dobro jutro."],
        )

        self.panel.steps_list.setCurrentRow(0)
        self.panel._move_step(1)
        self.assertEqual(self.panel.steps_list.item(0).text(), "Say: Dobro jutro.")

        self.panel.steps_list.setCurrentRow(0)  # select the moved step again
        self.panel.step_editor.set_step({"kind": "say", "text": "Izmijenjeno."})
        self.panel._update_step()
        self.assertEqual(self.panel.steps_list.item(0).text(), "Say: Izmijenjeno.")

        self.panel._remove_step()
        self.assertEqual(self.panel.steps_list.count(), 1)

    def test_save_uses_visual_steps_and_publishes_them(self) -> None:
        self.panel._set_steps([{"kind": "module", "action": "start", "module": "reader"}])
        self.panel.name_input.setText("Jutarnji režim")
        self.panel._save()
        self.assertEqual(
            self.definition["steps"],
            [{"kind": "module", "action": "start", "module": "reader"}],
        )
        self.assertEqual(self.definition["name"], "Jutarnji režim")

    def test_unsaved_form_draft_is_included_on_save(self) -> None:
        self.panel._set_steps([])
        self.panel.name_input.setText("novo")
        self.panel.step_editor.set_step({"kind": "say", "text": "Dobrodošli."})
        self.panel._save()
        self.assertEqual(
            self.definition["steps"], [{"kind": "say", "text": "Dobrodošli."}]
        )
        self.assertEqual(self.panel.steps_list.count(), 1)


if __name__ == "__main__":
    unittest.main()

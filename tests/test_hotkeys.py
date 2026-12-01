import unittest

from core.hotkey_manager import HotkeyManager, normalize_hotkey
from core.event_bus import EventBus


class HotkeyTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(normalize_hotkey("alt+v"), frozenset({"alt", "v"}))
        self.assertEqual(normalize_hotkey("CTRL+SHIFT+E"), frozenset({"ctrl", "shift", "e"}))
        self.assertEqual(normalize_hotkey("<alt>+space"), frozenset({"alt", "space"}))
        self.assertEqual(normalize_hotkey("cmd+,"), frozenset({"cmd", ","}))

    def test_modifier_only_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize_hotkey("alt")
        with self.assertRaises(ValueError):
            normalize_hotkey("   ")

    def test_invalid_binding_skipped_with_warning(self):
        bus = EventBus()
        warnings = []
        bus.subscribe("system.warning", lambda topic, payload: warnings.append(payload))
        manager = HotkeyManager(bus, {"toggle:eye": "alt+e", "bad": "shift"})
        self.assertEqual(set(manager.bindings), {"toggle:eye"})
        self.assertTrue(warnings)


if __name__ == "__main__":
    unittest.main()

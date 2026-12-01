import unittest

from core.event_bus import EventBus
from modules.voice_control.commands import CommandRegistry, BUILTIN_COMMANDS


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.registry = CommandRegistry(BUILTIN_COMMANDS)

    def test_regex_matching(self):
        command, match = self.registry.match("molim te, klikni sada")
        self.assertEqual(command.command_id, "click")
        self.assertIsNotNone(match)

    def test_capture_groups(self):
        command, match = self.registry.match("napiši Zdravo svete")
        self.assertEqual(command.action, "type_text")
        self.assertEqual(match.groupdict()["text"], "Zdravo svete")

    def test_open_command(self):
        command, match = self.registry.match("otvori chrome")
        self.assertEqual(command.action, "open")
        self.assertEqual(match.groupdict()["target"], "chrome")

    def test_disabled_command_is_skipped(self):
        self.registry.set_enabled("click", False)
        self.assertIsNone(self.registry.match("klikni"))

    def test_config_roundtrip(self):
        saved = self.registry.to_config()
        restored = CommandRegistry(saved)
        self.assertEqual(len(restored.commands), len(self.registry.commands))
        self.assertEqual(restored.match("scroll down")[0].action, "scroll_down")

    def test_invalid_regex_does_not_crash(self):
        registry = CommandRegistry([{"id": "bad", "pattern": "([unclosed"}])
        self.assertEqual(registry.commands, [])


if __name__ == "__main__":
    unittest.main()

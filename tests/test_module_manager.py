import unittest

from core.event_bus import EventBus
from core.module_base import ModuleBase
from core.module_manager import ModuleManager


class FakeModule(ModuleBase):
    module_id = "fake"
    display_name = "Fake Module"

    def __init__(self, bus, config=None):
        super().__init__(bus, config)
        self.starts = 0
        self.stops = 0
        self.configured_with = None

    def start(self):
        self.starts += 1
        if self.settings.get("fail"):
            raise RuntimeError("simulated hardware failure")

    def stop(self):
        self.stops += 1

    def configure(self, settings):
        self.settings.update(settings)
        self.configured_with = dict(settings)


class ModuleManagerTests(unittest.TestCase):
    def setUp(self):
        self.bus = EventBus()
        # Keep the descriptor itself; assigning the unwrapped function would
        # turn it into a bound method and break later test modules.
        self.original_config_for = ModuleManager.__dict__["config_for"]
        ModuleManager.config_for = staticmethod(lambda module_id: {"seed": 42})
        self.manager = ModuleManager(self.bus, {"fake": FakeModule})
        self.module = self.manager.get("fake")

    def tearDown(self):
        ModuleManager.config_for = self.original_config_for
        self.manager.shutdown()

    def test_factory_receives_config(self):
        self.assertEqual(self.module.settings["seed"], 42)

    def test_start_is_idempotent(self):
        self.assertTrue(self.manager.start_module("fake"))
        self.manager.start_module("fake")
        self.assertEqual(self.module.starts, 1)
        self.assertTrue(self.module.is_running)

    def test_toggle(self):
        self.assertTrue(self.manager.toggle_module("fake"))
        self.assertFalse(self.manager.toggle_module("fake"))
        self.assertEqual(self.module.stops, 1)

    def test_start_failure_becomes_error_event(self):
        errors = []
        self.bus.subscribe("system.error", lambda topic, payload: errors.append(payload))
        self.manager.configure_module("fake", {"fail": True})
        self.assertFalse(self.manager.start_module("fake"))
        self.assertEqual(self.module.state.value, "error")
        self.assertEqual(errors[0]["message"], "simulated hardware failure")

    def test_bus_toggle_request(self):
        self.bus.publish("module.toggle", {"module": "fake"})
        self.assertTrue(self.module.is_running)
        self.bus.publish("module.toggle", {"module": "fake"})
        self.assertFalse(self.module.is_running)

    def test_unknown_module(self):
        self.assertFalse(self.manager.start_module("missing"))
        self.assertIsNone(self.manager.get("missing"))


if __name__ == "__main__":
    unittest.main()

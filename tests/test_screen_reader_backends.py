import unittest
from unittest import mock

from core.errors import DependencyMissingError
from modules.screen_reader import backends


class BackendSelectionTests(unittest.TestCase):
    def test_auto_falls_back_to_qt_when_native_backend_is_broken(self):
        error = DependencyMissingError("comtypes", "UIA type library failed to load")
        with mock.patch.object(backends.platform, "system", return_value="Windows"), mock.patch.object(
            backends, "WindowsUIABackend", side_effect=error
        ):
            backend = backends.create_backend("auto")

        self.assertEqual(backend.name, "qt")
        self.assertIn("UIA type library", backend.fallback_reason)

    def test_explicit_backend_still_reports_the_error(self):
        error = DependencyMissingError("comtypes", "Install comtypes")
        with mock.patch.object(backends, "WindowsUIABackend", side_effect=error):
            with self.assertRaises(DependencyMissingError):
                backends.create_backend("uia")

    def test_explicit_qt_backend_is_returned_directly(self):
        self.assertEqual(backends.create_backend("qt").name, "qt")


if __name__ == "__main__":
    unittest.main()

import unittest

from core.errors import CalibrationError
from modules.eye_tracker.calibration import (
    CalibrationModel,
    CalibrationSession,
    FIVE_POINTS,
    default_mapping,
)


class CalibrationTests(unittest.TestCase):
    def test_session_builds_identity_like_mapping(self):
        session = CalibrationSession(targets=FIVE_POINTS, min_samples=2)
        for index, target in enumerate(FIVE_POINTS):
            for _ in range(2):
                session.add(index, target)
        self.assertTrue(session.is_complete())
        model = session.compute()
        for target in FIVE_POINTS:
            mapped = model.map(*target)
            self.assertAlmostEqual(mapped[0], target[0], places=3)
            self.assertAlmostEqual(mapped[1], target[1], places=3)

    def test_incomplete_session_raises_clear_error(self):
        session = CalibrationSession(min_samples=2)
        session.add(0, (0.5, 0.1))
        with self.assertRaises(CalibrationError):
            session.compute()

    def test_model_json_roundtrip(self):
        model = CalibrationModel([0.0, 1.0, 0.0], [0.0, 0.0, 1.0])
        restored = CalibrationModel.from_dict(model.to_dict())
        self.assertIsNotNone(restored)
        self.assertEqual(restored.map(0.25, 0.75), (0.25, 0.75))
        self.assertIsNone(CalibrationModel.from_dict({}))

    def test_default_mapping_applies_sensitivity(self):
        self.assertAlmostEqual(default_mapping(0.6, 0.5, 2.0)[0], 0.7)
        self.assertEqual(default_mapping(9.0, -9.0, 1.0), (1.0, 0.0))


if __name__ == "__main__":
    unittest.main()

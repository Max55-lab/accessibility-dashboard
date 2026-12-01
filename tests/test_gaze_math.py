import unittest

from modules.eye_tracker.gaze import (
    classify_direction,
    eye_aspect_ratio,
    iris_center,
)


def blank_landmarks():
    return [(0.0, 0.0)] * 478


class GazeMathTests(unittest.TestCase):
    def test_ear_open_eye_greater_than_closed(self):
        points = blank_landmarks()
        # Left eye contour: 33,160,158,133,153,144
        open_points = {
            33: (0.30, 0.50),
            160: (0.35, 0.45),
            158: (0.38, 0.46),
            133: (0.50, 0.50),
            153: (0.42, 0.46),
            144: (0.45, 0.45),
        }
        for index, point in open_points.items():
            points[index] = point
        open_ear = eye_aspect_ratio(points, (33, 160, 158, 133, 153, 144))
        # During a blink the upper and lower lids meet at the same point;
        # equal y alone is not enough because EAR uses Euclidean distance.
        for upper, lower in ((160, 144), (158, 153)):
            points[upper] = points[lower] = (0.40, 0.50)
        closed_ear = eye_aspect_ratio(points, (33, 160, 158, 133, 153, 144))
        self.assertGreater(open_ear, 0.2)
        self.assertAlmostEqual(closed_ear, 0.0)
        self.assertGreater(open_ear, closed_ear)

    def test_iris_center_averages_landmarks(self):
        points = blank_landmarks()
        for i in range(468, 473):
            points[i] = (0.4 + 0.02 * i, 0.6)
        center = iris_center(points)
        expected = sum(0.4 + 0.02 * i for i in range(468, 473)) / 5
        self.assertAlmostEqual(center[0], expected)
        self.assertAlmostEqual(center[1], 0.6)

    def test_direction_classification(self):
        self.assertEqual(classify_direction(0.95, 0.5), "right")
        self.assertEqual(classify_direction(0.05, 0.5), "left")
        self.assertEqual(classify_direction(0.5, 0.95), "down")
        self.assertEqual(classify_direction(0.5, 0.05), "up")
        self.assertEqual(classify_direction(0.5, 0.5), "centre")


if __name__ == "__main__":
    unittest.main()

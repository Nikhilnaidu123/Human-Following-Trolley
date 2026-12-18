import unittest

import numpy as np

from src.main import choose_target


class FakeBox:
    def __init__(self, class_id, confidence, coordinates):
        self.cls = np.array([class_id])
        self.conf = np.array([confidence])
        self.xyxy = np.array([coordinates])


class FakeResult:
    def __init__(self, boxes):
        self.boxes = boxes


class VisionTests(unittest.TestCase):
    def test_selects_largest_confident_person_and_clamps_to_frame(self):
        boxes = [
            FakeBox(0, 0.9, [-10, 20, 110, 220]),
            FakeBox(0, 0.8, [200, 30, 500, 450]),
            FakeBox(1, 0.99, [0, 0, 640, 480]),
            FakeBox(0, 0.2, [0, 0, 640, 480]),
        ]

        target = choose_target([FakeResult(boxes)], 640, 480, 0.5)

        self.assertEqual(target, (200, 30, 500, 450))

    def test_returns_none_when_no_person_is_available(self):
        self.assertIsNone(choose_target([FakeResult(None)], 640, 480, 0.5))
        self.assertIsNone(choose_target([], 640, 480, 0.5))


if __name__ == "__main__":
    unittest.main()

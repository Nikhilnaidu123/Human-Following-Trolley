import unittest

from src.navigation import calculate_motion


class NavigationTests(unittest.TestCase):
    def command(self, **overrides):
        values = {
            "box_width": 100,
            "box_height": 250,
            "frame_width": 640,
            "frame_height": 480,
            "box_center_x": 320,
            "obstacle_distance_cm": -1,
            "stop_distance_cm": -1,
            "estimated_distance_cm": -1,
        }
        values.update(overrides)
        return calculate_motion(**values)

    def test_person_on_left_turns_left(self):
        command = self.command(box_center_x=100)
        self.assertEqual(command.code, "L")
        self.assertLessEqual(command.speed, 100)

    def test_person_on_right_turns_right(self):
        command = self.command(box_center_x=540)
        self.assertEqual(command.code, "R")

    def test_person_in_center_moves_forward(self):
        command = self.command()
        self.assertEqual(command.code, "F")

    def test_near_obstacle_stops_before_turning(self):
        command = self.command(box_center_x=540, obstacle_distance_cm=20)
        self.assertEqual(command.code, "S")
        self.assertEqual(command.reason, "Obstacle detected")

    def test_zero_obstacle_distance_is_treated_as_blocked(self):
        command = self.command(obstacle_distance_cm=0)
        self.assertEqual(command.code, "S")

    def test_visually_close_person_stops_before_turning(self):
        command = self.command(box_width=400, box_height=300, box_center_x=100)
        self.assertEqual(command.code, "S")
        self.assertEqual(command.reason, "Person appears too close")

    def test_measured_follow_distance_stops(self):
        command = self.command(stop_distance_cm=35, estimated_distance_cm=30)
        self.assertEqual(command.code, "S")

    def test_turn_speed_respects_configured_maximum(self):
        command = self.command(box_center_x=100, max_speed=80)
        self.assertEqual(command.speed, 40)

    def test_invalid_frame_dimensions_raise(self):
        with self.assertRaises(ValueError):
            self.command(frame_width=0)


if __name__ == "__main__":
    unittest.main()

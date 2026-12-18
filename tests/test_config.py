import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.main import create_parser, load_config, run


class ConfigTests(unittest.TestCase):
    def test_project_config_loads_and_motors_default_to_disabled(self):
        config = load_config("config.json")
        args = create_parser().parse_args([])

        self.assertEqual(config["inference_size"], 416)
        self.assertFalse(args.enable_motors)

    def test_headless_mode_can_be_enabled_without_enabling_motors(self):
        args = create_parser().parse_args(["--headless", "--no-motor"])

        self.assertTrue(args.headless)
        self.assertFalse(args.enable_motors)

    @patch("ultralytics.YOLO")
    @patch("src.main.cv2.VideoCapture")
    @patch("src.main.cv2.imshow")
    @patch("src.main.cv2.waitKey")
    @patch("src.main.cv2.destroyAllWindows")
    def test_headless_run_does_not_open_a_display(
        self,
        destroy_windows,
        wait_key,
        show_image,
        video_capture,
        yolo,
    ):
        config = load_config("config.json")
        config["status_server_host"] = "127.0.0.1"
        config["status_server_port"] = 0
        camera = video_capture.return_value
        camera.isOpened.return_value = True
        camera.read.return_value = (False, None)

        with self.assertRaisesRegex(RuntimeError, "Camera stopped returning frames"):
            run(config, camera_index=0, enable_motors=False, headless=True)

        show_image.assert_not_called()
        wait_key.assert_not_called()
        destroy_windows.assert_not_called()

    def test_invalid_config_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "config.json"
            config = load_config("config.json")
            config["camera_index"] = -1
            config_path.write_text(json.dumps(config), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "camera_index"):
                load_config(config_path)

    def test_enrollment_directory_must_stay_inside_project(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "config.json"
            config = load_config("config.json")
            config["enrollment_directory"] = "../outside"
            config_path.write_text(json.dumps(config), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "enrollment_directory"):
                load_config(config_path)

    def test_motor_mode_is_blocked_until_identity_recognition_is_validated(self):
        with self.assertRaisesRegex(RuntimeError, "face-and-clothing recognition"):
            run({}, camera_index=0, enable_motors=True)


if __name__ == "__main__":
    unittest.main()

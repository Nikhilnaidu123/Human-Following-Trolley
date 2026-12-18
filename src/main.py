import argparse
import json
import logging
from math import isfinite
from pathlib import Path
from typing import Any

import cv2

if __package__:
    from .motor_bridge import MotorBridge
    from .navigation import MotionCommand, calculate_motion
    from .phone_beacon import PhoneBeaconMonitor
    from .status_api import StatusApiServer, StatusStore
else:
    from motor_bridge import MotorBridge
    from navigation import MotionCommand, calculate_motion
    from phone_beacon import PhoneBeaconMonitor
    from status_api import StatusApiServer, StatusStore


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path)
    if not config_path.is_absolute():
        config_path = PROJECT_ROOT / config_path

    try:
        with config_path.open("r", encoding="utf-8") as file:
            config = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not load configuration '{config_path}': {error}") from error

    if not isinstance(config, dict):
        raise ValueError("Configuration must be a JSON object")

    required_keys = {
        "camera_index",
        "model",
        "confidence",
        "serial_port",
        "serial_baud",
        "target_follow_area",
        "center_dead_zone",
        "stop_distance_cm",
        "obstacle_distance_cm",
        "frame_width",
        "frame_height",
        "inference_size",
        "max_motor_speed",
        "status_server_host",
        "status_server_port",
        "ble_presence_enabled",
        "ble_service_uuid",
        "enrollment_directory",
    }
    missing_keys = required_keys.difference(config)
    if missing_keys:
        raise ValueError(f"Configuration is missing keys: {', '.join(sorted(missing_keys))}")

    if type(config["camera_index"]) is not int or config["camera_index"] < 0:
        raise ValueError("camera_index must be a non-negative integer")
    if not isinstance(config["model"], str) or not config["model"].strip():
        raise ValueError("model must be a non-empty string")
    if (
        not isinstance(config["confidence"], (int, float))
        or not isfinite(config["confidence"])
        or not 0 < config["confidence"] <= 1
    ):
        raise ValueError("confidence must be greater than 0 and at most 1")
    if type(config["serial_baud"]) is not int or config["serial_baud"] <= 0:
        raise ValueError("serial_baud must be a positive integer")
    if config["serial_port"] is not None and not isinstance(config["serial_port"], str):
        raise ValueError("serial_port must be a string or null")
    if (
        type(config["frame_width"]) is not int
        or type(config["frame_height"]) is not int
        or config["frame_width"] <= 0
        or config["frame_height"] <= 0
    ):
        raise ValueError("Camera frame dimensions must be positive")
    if (
        type(config["inference_size"]) is not int
        or config["inference_size"] < 32
        or config["inference_size"] % 32 != 0
    ):
        raise ValueError("inference_size must be a positive multiple of 32")
    if type(config["max_motor_speed"]) is not int or not 1 <= config["max_motor_speed"] <= 255:
        raise ValueError("max_motor_speed must be between 1 and 255")
    for key in ("target_follow_area", "center_dead_zone", "stop_distance_cm", "obstacle_distance_cm"):
        if not isinstance(config[key], (int, float)) or not isfinite(config[key]):
            raise ValueError(f"{key} must be a finite number")
    if config["target_follow_area"] <= 0:
        raise ValueError("target_follow_area must be positive")
    if not 0 <= config["center_dead_zone"] < 1:
        raise ValueError("center_dead_zone must be between 0 and 1")
    if config["stop_distance_cm"] <= 0 or config["obstacle_distance_cm"] <= 0:
        raise ValueError("Distance thresholds must be positive")
    if not isinstance(config["status_server_host"], str) or not config["status_server_host"]:
        raise ValueError("status_server_host must be a non-empty string")
    if (
        type(config["status_server_port"]) is not int
        or not 1 <= config["status_server_port"] <= 65535
    ):
        raise ValueError("status_server_port must be between 1 and 65535")
    if type(config["ble_presence_enabled"]) is not bool:
        raise ValueError("ble_presence_enabled must be true or false")
    if not isinstance(config["ble_service_uuid"], str) or not config["ble_service_uuid"]:
        raise ValueError("ble_service_uuid must be a non-empty string")
    if (
        not isinstance(config["enrollment_directory"], str)
        or not config["enrollment_directory"].strip()
        or Path(config["enrollment_directory"]).is_absolute()
        or ".." in Path(config["enrollment_directory"]).parts
    ):
        raise ValueError("enrollment_directory must be a safe relative path")

    return config


def choose_target(
    results: Any,
    frame_width: int,
    frame_height: int,
    min_confidence: float,
) -> tuple[int, int, int, int] | None:
    if frame_width <= 0 or frame_height <= 0:
        raise ValueError("Frame dimensions must be positive")
    if not results or results[0].boxes is None:
        return None

    target = None
    largest_area = 0
    for box in results[0].boxes:
        if int(box.cls[0]) != 0 or float(box.conf[0]) < min_confidence:
            continue

        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
        x1 = max(0, min(frame_width, x1))
        y1 = max(0, min(frame_height, y1))
        x2 = max(0, min(frame_width, x2))
        y2 = max(0, min(frame_height, y2))
        area = (x2 - x1) * (y2 - y1)
        if area > largest_area:
            largest_area = area
            target = (x1, y1, x2, y2)

    return target


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Automatic Human Following Trolley")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "config.json")
    parser.add_argument("--camera", type=int, default=None, help="Override the configured camera index")
    motor_mode = parser.add_mutually_exclusive_group()
    motor_mode.add_argument(
        "--enable-motors",
        action="store_true",
        help="Send commands to the configured motor controller (hardware mode)",
    )
    motor_mode.add_argument(
        "--no-motor",
        action="store_true",
        help="Explicitly run without sending commands to a motor controller",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run without opening a camera display window",
    )
    return parser


def run(
    config: dict[str, Any],
    camera_index: int,
    enable_motors: bool,
    headless: bool = False,
) -> None:
    if enable_motors:
        raise RuntimeError(
            "Motor mode is disabled until face-and-clothing recognition is implemented "
            "and validated on the trolley."
        )

    from ultralytics import YOLO

    motor = MotorBridge(
        port=config["serial_port"],
        baud=config["serial_baud"],
        dry_run=not enable_motors,
    )
    camera = None
    status_store = StatusStore()
    status_server = None
    phone_monitor = None

    try:
        model = YOLO(config["model"])
        camera = cv2.VideoCapture(camera_index)
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, config["frame_width"])
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, config["frame_height"])
        if not camera.isOpened():
            raise RuntimeError(f"Could not open camera index {camera_index}")

        motor.connect()
        status_server = StatusApiServer(
            status_store,
            config["status_server_host"],
            config["status_server_port"],
            enrollment_directory=PROJECT_ROOT / config["enrollment_directory"],
        )
        status_server.start()
        if config["ble_presence_enabled"]:
            phone_monitor = PhoneBeaconMonitor(
                status_store,
                config["ble_service_uuid"],
            )
            phone_monitor.start()
        else:
            status_store.set_ble_status("disabled")

        if enable_motors:
            print("MOTOR MODE ENABLED. Keep the wheels raised during initial tests.")
        else:
            print("SAFE DRY RUN: motor output is disabled.")
        print(f"Status API listening on port {config['status_server_port']}.")
        if headless:
            print("Headless mode is active; stop the systemd service to exit.")
        else:
            print("Press 'q' to quit, 's' to latch stop, or 'r' to resume.")

        manual_stop = False
        while True:
            ok, frame = camera.read()
            if not ok:
                raise RuntimeError("Camera stopped returning frames")

            results = model.predict(
                frame,
                imgsz=config["inference_size"],
                conf=config["confidence"],
                classes=[0],
                verbose=False,
            )
            target = choose_target(
                results,
                frame.shape[1],
                frame.shape[0],
                config["confidence"],
            )

            if manual_stop:
                command = MotionCommand("S", 0, "Manual stop latched")
            elif target is None:
                command = MotionCommand("S", 0, "Person not found")
            else:
                x1, y1, x2, y2 = target
                center_x = (x1 + x2) // 2
                command = calculate_motion(
                    box_width=x2 - x1,
                    box_height=y2 - y1,
                    frame_width=frame.shape[1],
                    frame_height=frame.shape[0],
                    box_center_x=center_x,
                    obstacle_distance_cm=-1,
                    stop_distance_cm=config["stop_distance_cm"],
                    estimated_distance_cm=-1,
                    obstacle_threshold_cm=config["obstacle_distance_cm"],
                    target_follow_area=config["target_follow_area"],
                    center_dead_zone=config["center_dead_zone"],
                    max_speed=config["max_motor_speed"],
                )
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.circle(frame, (center_x, (y1 + y2) // 2), 5, (255, 0, 0), -1)

            motor.send(command.code, command.speed)
            status_store.update(
                running=True,
                person_visible=target is not None,
                motion_code=command.code,
                reason=command.reason,
            )
            cv2.putText(
                frame,
                command.reason.upper(),
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 255) if command.code != "S" else (0, 0, 255),
                2,
            )
            if headless:
                key = -1
            else:
                cv2.imshow("Human Following Trolley", frame)
                key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("s"):
                manual_stop = True
                motor.stop()
            elif key == ord("r"):
                manual_stop = False

    finally:
        status_store.update(
            running=False,
            person_visible=False,
            motion_code="S",
            reason="Application stopped",
        )
        try:
            if motor.connected:
                motor.stop()
        finally:
            try:
                motor.close()
            finally:
                try:
                    if camera is not None:
                        camera.release()
                    if not headless:
                        cv2.destroyAllWindows()
                finally:
                    try:
                        if phone_monitor is not None:
                            phone_monitor.close()
                    finally:
                        if status_server is not None:
                            status_server.close()


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = create_parser().parse_args(argv)
    config = load_config(args.config)
    camera_index = args.camera if args.camera is not None else config["camera_index"]
    if camera_index < 0:
        raise ValueError("Camera index must be non-negative")
    run(
        config,
        camera_index,
        enable_motors=args.enable_motors,
        headless=args.headless,
    )


if __name__ == "__main__":
    main()

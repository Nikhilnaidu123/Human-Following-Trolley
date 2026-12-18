from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class MotionCommand:
    code: str
    speed: int
    reason: str


def calculate_motion(
    box_width: int,
    box_height: int,
    frame_width: int,
    frame_height: int,
    box_center_x: int,
    obstacle_distance_cm: float | None = -1,
    stop_distance_cm: float = -1,
    estimated_distance_cm: float | None = -1,
    obstacle_threshold_cm: float = 25,
    target_follow_area: float = 0.18,
    center_dead_zone: float = 0.12,
    max_speed: int = 100,
) -> MotionCommand:
    if frame_width <= 0 or frame_height <= 0 or box_width <= 0 or box_height <= 0:
        raise ValueError("Frame and person-box dimensions must be positive")
    if not 0 <= box_center_x <= frame_width:
        raise ValueError("Person center must be within the camera frame")
    if not 1 <= max_speed <= 255:
        raise ValueError("max_speed must be between 1 and 255")
    if obstacle_threshold_cm <= 0 or target_follow_area <= 0:
        raise ValueError("Distance and follow-area thresholds must be positive")
    if not 0 <= center_dead_zone < 1:
        raise ValueError("center_dead_zone must be between 0 and 1")
    for distance in (obstacle_distance_cm, stop_distance_cm, estimated_distance_cm):
        if distance is not None and not isfinite(distance):
            raise ValueError("Distance values must be finite")

    if (
        obstacle_distance_cm is not None
        and 0 <= obstacle_distance_cm < obstacle_threshold_cm
    ):
        return MotionCommand("S", 0, "Obstacle detected")

    if (
        stop_distance_cm > 0
        and estimated_distance_cm is not None
        and estimated_distance_cm >= 0
        and estimated_distance_cm <= stop_distance_cm
    ):
        return MotionCommand("S", 0, "Following distance reached")

    area_ratio = (box_width * box_height) / (frame_width * frame_height)
    close_area = target_follow_area * 1.35
    if area_ratio > close_area:
        return MotionCommand("S", 0, "Person appears too close")

    turn_speed = max(1, max_speed // 2)
    x_offset = (box_center_x - frame_width / 2) / (frame_width / 2)
    if x_offset < -center_dead_zone:
        return MotionCommand("L", turn_speed, "Person is on the left")
    if x_offset > center_dead_zone:
        return MotionCommand("R", turn_speed, "Person is on the right")

    if (
        stop_distance_cm > 0
        and estimated_distance_cm is not None
        and estimated_distance_cm >= 0
    ):
        if estimated_distance_cm > stop_distance_cm + 30:
            return MotionCommand("F", max_speed, "Person is too far")
        return MotionCommand("F", turn_speed, "Maintaining following distance")

    if area_ratio < target_follow_area * 0.65:
        return MotionCommand("F", max_speed, "Person appears too far")
    return MotionCommand("F", turn_speed, "Following")

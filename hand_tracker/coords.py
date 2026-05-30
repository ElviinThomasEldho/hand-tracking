"""Coordinate mapping between camera frame and screen space."""

from __future__ import annotations


def active_region_bounds(
    frame_width: int,
    frame_height: int,
    margin: float,
) -> tuple[float, float, float, float]:
    """Return x_min, y_min, x_max, y_max for the central active tracking region."""
    if margin <= 0.0:
        return 0.0, 0.0, float(frame_width - 1), float(frame_height - 1)

    x_min = frame_width * margin
    y_min = frame_height * margin
    x_max = frame_width * (1.0 - margin) - 1.0
    y_max = frame_height * (1.0 - margin) - 1.0

    if x_max <= x_min or y_max <= y_min:
        return 0.0, 0.0, float(frame_width - 1), float(frame_height - 1)

    return x_min, y_min, x_max, y_max


def frame_to_screen(
    frame_x: float,
    frame_y: float,
    frame_width: int,
    frame_height: int,
    screen_width: int,
    screen_height: int,
    *,
    margin: float = 0.0,
) -> tuple[float, float]:
    """Map a camera-frame point to screen coordinates using the active region."""
    if frame_width <= 1 or frame_height <= 1 or screen_width <= 1 or screen_height <= 1:
        return 0.0, 0.0

    x_min, y_min, x_max, y_max = active_region_bounds(frame_width, frame_height, margin)
    frame_x = max(x_min, min(x_max, frame_x))
    frame_y = max(y_min, min(y_max, frame_y))

    region_w = x_max - x_min
    region_h = y_max - y_min
    if region_w <= 0 or region_h <= 0:
        return 0.0, 0.0

    screen_x = ((frame_x - x_min) / region_w) * (screen_width - 1)
    screen_y = ((frame_y - y_min) / region_h) * (screen_height - 1)
    return screen_x, screen_y


def screen_to_frame(
    screen_x: float,
    screen_y: float,
    frame_width: int,
    frame_height: int,
    screen_width: int,
    screen_height: int,
    *,
    margin: float = 0.0,
) -> tuple[int, int]:
    """Map screen coordinates back into the camera frame."""
    if screen_width <= 1 or screen_height <= 1:
        return 0, 0

    x_min, y_min, x_max, y_max = active_region_bounds(frame_width, frame_height, margin)
    region_w = x_max - x_min
    region_h = y_max - y_min
    if region_w <= 0 or region_h <= 0:
        return 0, 0

    frame_x = x_min + (screen_x / (screen_width - 1)) * region_w
    frame_y = y_min + (screen_y / (screen_height - 1)) * region_h
    return int(frame_x), int(frame_y)


def region_rect_pixels(
    frame_width: int,
    frame_height: int,
    margin: float,
) -> tuple[int, int, int, int]:
    """Return x1, y1, x2, y2 pixel rect for drawing the active region."""
    x_min, y_min, x_max, y_max = active_region_bounds(frame_width, frame_height, margin)
    return int(x_min), int(y_min), int(x_max), int(y_max)

"""Drawing overlays for hand tracking visualization."""

from __future__ import annotations

from collections import deque

import cv2
import numpy as np
from mediapipe.tasks.python.vision import HandLandmarksConnections
from mediapipe.tasks.python.vision import drawing_utils as mp_drawing

from hand_tracker.hands import HandResult
from hand_tracker.coords import region_rect_pixels
from hand_tracker.gestures import MouseControlState
from hand_tracker.tuning import TuningParams


class OverlayRenderer:
    """Render hand skeletons, FPS, and labels on video frames."""

    def __init__(self, fps_window: int = 10) -> None:
        self._connections = HandLandmarksConnections.HAND_CONNECTIONS
        self._frame_times: deque[float] = deque(maxlen=fps_window)
        self._last_timestamp: float | None = None

    def render(
        self,
        frame: np.ndarray,
        hands: list[HandResult],
        *,
        flip: bool = True,
        draw_overlay: bool = True,
        mouse_state: MouseControlState | None = None,
        tuning: TuningParams | None = None,
    ) -> np.ndarray:
        """Draw overlays on a copy of the frame."""
        output = frame.copy()

        if draw_overlay:
            for hand in hands:
                mp_drawing.draw_landmarks(
                    output,
                    hand.raw_landmarks,
                    self._connections,
                    mp_drawing.DrawingSpec(color=mp_drawing.WHITE_COLOR, thickness=2, circle_radius=2),
                    mp_drawing.DrawingSpec(color=mp_drawing.WHITE_COLOR, thickness=2),
                )

        if flip:
            output = cv2.flip(output, 1)

        fps = self._update_fps()
        self._draw_fps(output, fps)
        self._draw_hand_count(output, len(hands))

        if draw_overlay:
            self._draw_hand_labels(output, hands, mirrored=flip)

        if tuning is not None and tuning.active_margin > 0:
            self._draw_active_region(output, tuning.active_margin)

        if mouse_state is not None:
            self._draw_mouse_state(output, mouse_state)

        if tuning is not None:
            self._draw_tuning_panel(output, tuning)

        return output

    def _update_fps(self) -> float:
        timestamp = cv2.getTickCount() / cv2.getTickFrequency()
        if self._last_timestamp is not None:
            delta = timestamp - self._last_timestamp
            if delta > 0:
                self._frame_times.append(1.0 / delta)
        self._last_timestamp = timestamp

        if not self._frame_times:
            return 0.0
        return sum(self._frame_times) / len(self._frame_times)

    @staticmethod
    def _draw_fps(frame: np.ndarray, fps: float) -> None:
        cv2.putText(
            frame,
            f"FPS: {fps:.1f}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

    @staticmethod
    def _draw_hand_count(frame: np.ndarray, count: int) -> None:
        cv2.putText(
            frame,
            f"Hands: {count}",
            (10, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    @staticmethod
    def _draw_hand_labels(frame: np.ndarray, hands: list[HandResult], *, mirrored: bool = False) -> None:
        width = frame.shape[1]
        for index, hand in enumerate(hands):
            if not hand.landmarks:
                continue

            x, y = hand.landmarks[0]
            if mirrored:
                x = width - x
            cv2.putText(
                frame,
                f"{hand.handedness} ({index + 1})",
                (x - 40, y - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 200, 255),
                2,
                cv2.LINE_AA,
            )

    @staticmethod
    def _draw_mouse_state(frame: np.ndarray, mouse_state: MouseControlState) -> None:
        if mouse_state.index_tip is not None:
            cv2.circle(frame, mouse_state.index_tip, 7, (200, 200, 200), 2, cv2.LINE_AA)
            cv2.putText(
                frame,
                "I",
                (mouse_state.index_tip[0] - 5, mouse_state.index_tip[1] + 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (200, 200, 200),
                1,
                cv2.LINE_AA,
            )

        if mouse_state.thumb_tip is not None:
            cv2.circle(frame, mouse_state.thumb_tip, 7, (0, 220, 255), 2, cv2.LINE_AA)
            cv2.putText(
                frame,
                "T",
                (mouse_state.thumb_tip[0] - 5, mouse_state.thumb_tip[1] + 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (0, 220, 255),
                1,
                cv2.LINE_AA,
            )
            if mouse_state.index_tip is not None:
                cv2.line(
                    frame,
                    mouse_state.index_tip,
                    mouse_state.thumb_tip,
                    (120, 120, 120),
                    1,
                    cv2.LINE_AA,
                )

        if mouse_state.cursor_tip is not None:
            color = (0, 0, 255) if mouse_state.clicked else (255, 100, 0)
            radius = 16 if mouse_state.clicked else 12
            cv2.circle(frame, mouse_state.cursor_tip, radius, color, 2, cv2.LINE_AA)
            cv2.circle(frame, mouse_state.cursor_tip, 4, color, -1, cv2.LINE_AA)

            anchor_tip = mouse_state.thumb_tip
            if anchor_tip is not None:
                cv2.line(frame, anchor_tip, mouse_state.cursor_tip, color, 1, cv2.LINE_AA)

        status_y = 90
        modifier_label = (mouse_state.modifier_hand or "Left").lower()
        if mouse_state.modifier_cycling:
            modifier_status = f"{modifier_label}: Alt+Tab cycling (every 1.5s)"
        elif mouse_state.modifier_pinch_count == 1:
            modifier_status = f"{modifier_label}: pinch again and hold (2x)"
        elif mouse_state.modifier_pinching:
            modifier_status = f"{modifier_label}: pinch again (2x then hold)"
        else:
            modifier_status = None

        if mouse_state.active:
            hand_label = (mouse_state.control_hand or "control hand").lower()
            status = f"Cursor: ON ({hand_label} thumb)"
            if mouse_state.fist:
                status = "FIST - close window"
            elif mouse_state.triple_pinching:
                status = "TRIPLE PINCH - double click"
            elif mouse_state.scrolling:
                status = "SCROLL - move up/down"
            elif mouse_state.pinching:
                status = "Pinch hold - scroll"
                count = mouse_state.pinch_count
                if count == 1:
                    status = "Pinch again (2x = click)"
            elif mouse_state.pinch_count == 1:
                status = "Pinch again (2x = click)"
            if mouse_state.double_clicked:
                status = "DOUBLE CLICK"
            elif mouse_state.single_clicked:
                status = "CLICK"
            if mouse_state.closed_window:
                status = "CLOSE"
            if mouse_state.switched_window:
                status = "CYCLE WINDOW"
            elif modifier_status is not None:
                status = modifier_status
            cv2.putText(
                frame,
                status,
                (10, status_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 255),
                2,
                cv2.LINE_AA,
            )
        else:
            status = modifier_status or "Cursor: show right or left hand"
            if mouse_state.switched_window:
                status = "CYCLE WINDOW"
            cv2.putText(
                frame,
                status,
                (10, status_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 165, 255) if modifier_status is None else (0, 255, 255),
                2,
                cv2.LINE_AA,
            )

    @staticmethod
    def _draw_active_region(frame: np.ndarray, margin: float) -> None:
        height, width = frame.shape[:2]
        x1, y1, x2, y2 = region_rect_pixels(width, height, margin)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 128), 2, cv2.LINE_AA)
        cv2.putText(
            frame,
            "Active region -> full screen",
            (x1 + 8, max(y1 - 8, 20)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 128),
            1,
            cv2.LINE_AA,
        )

    @staticmethod
    def _draw_tuning_panel(frame: np.ndarray, tuning: TuningParams) -> None:
        lines = tuning.lines()
        panel_width = 290
        line_height = 22
        panel_height = 28 + line_height * (len(lines) + 1)
        x0 = max(10, frame.shape[1] - panel_width - 10)
        y0 = 10

        overlay = frame.copy()
        cv2.rectangle(
            overlay,
            (x0, y0),
            (x0 + panel_width, y0 + panel_height),
            (20, 20, 20),
            -1,
        )
        cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)
        cv2.rectangle(
            frame,
            (x0, y0),
            (x0 + panel_width, y0 + panel_height),
            (80, 200, 255),
            1,
        )

        cv2.putText(
            frame,
            "Fine tuning (click window, Shift+key)",
            (x0 + 10, y0 + 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (80, 200, 255),
            1,
            cv2.LINE_AA,
        )

        changed_map = {
            "active_margin": "Active margin",
            "det": "Detection",
            "track": "Tracking",
            "smooth_min_cutoff": "Smooth cutoff",
            "smooth_beta": "Smooth beta",
            "dead_zone": "Dead zone",
            "ema_alpha": "EMA alpha",
            "max_step": "Max step",
        }
        changed_label = changed_map.get(tuning.last_changed, "")

        for index, (label, value, keys) in enumerate(lines):
            y = y0 + 42 + index * line_height
            color = (0, 255, 255) if label == changed_label else (220, 220, 220)
            cv2.putText(
                frame,
                f"[{keys}] {label}: {value}",
                (x0 + 10, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.46,
                color,
                1,
                cv2.LINE_AA,
            )

"""MediaPipe HandLandmarker detection wrapper."""

from __future__ import annotations

import time
from dataclasses import dataclass

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import HandLandmarker, HandLandmarkerOptions, RunningMode
from mediapipe.tasks.python.vision.hand_landmarker import HandLandmarkerResult as MpHandLandmarkerResult

from hand_tracker.model_utils import get_model_path


@dataclass
class HandResult:
    """Structured output for a single detected hand."""

    landmarks: list[tuple[int, int]]
    handedness: str
    raw_landmarks: list


class HandDetector:
    """Detect hand landmarks using the MediaPipe Tasks HandLandmarker API."""

    def __init__(
        self,
        max_hands: int = 2,
        model_complexity: int = 0,
        min_detection_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
    ) -> None:
        self._max_hands = max_hands
        self._model_complexity = model_complexity
        self._min_detection_confidence = min_detection_confidence
        self._min_tracking_confidence = min_tracking_confidence

        model_path = get_model_path(model_complexity)
        with model_path.open("rb") as model_file:
            self._model_buffer = model_file.read()

        self._landmarker = self._create_landmarker()
        self._start_time_ms = int(time.time() * 1000)
        self._frame_index = 0

    def _create_landmarker(self) -> HandLandmarker:
        options = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=self._model_buffer),
            running_mode=RunningMode.VIDEO,
            num_hands=self._max_hands,
            min_hand_detection_confidence=self._min_detection_confidence,
            min_hand_presence_confidence=self._min_detection_confidence,
            min_tracking_confidence=self._min_tracking_confidence,
        )
        return HandLandmarker.create_from_options(options)

    def configure(
        self,
        *,
        min_detection_confidence: float,
        min_tracking_confidence: float,
    ) -> None:
        """Recreate the landmarker when detection thresholds change."""
        if (
            min_detection_confidence == self._min_detection_confidence
            and min_tracking_confidence == self._min_tracking_confidence
        ):
            return

        self._min_detection_confidence = min_detection_confidence
        self._min_tracking_confidence = min_tracking_confidence
        self._landmarker.close()
        self._landmarker = self._create_landmarker()
        self._frame_index = 0
        self._start_time_ms = int(time.time() * 1000)

    def detect(self, frame_bgr: np.ndarray) -> list[HandResult]:
        """Detect hands in a BGR frame and return structured results."""
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)

        self._frame_index += 1
        timestamp_ms = self._start_time_ms + self._frame_index * 33
        results = self._landmarker.detect_for_video(mp_image, timestamp_ms)

        if not results.hand_landmarks:
            return []

        height, width = frame_bgr.shape[:2]
        handedness_labels = self._extract_handedness(results)

        hands: list[HandResult] = []
        for index, hand_landmarks in enumerate(results.hand_landmarks):
            pixel_landmarks = [
                (int(landmark.x * width), int(landmark.y * height))
                for landmark in hand_landmarks
            ]
            label = handedness_labels[index] if index < len(handedness_labels) else "Unknown"
            hands.append(
                HandResult(
                    landmarks=pixel_landmarks,
                    handedness=label,
                    raw_landmarks=hand_landmarks,
                )
            )

        return hands

    def close(self) -> None:
        """Release MediaPipe resources."""
        self._landmarker.close()

    @staticmethod
    def _extract_handedness(results: MpHandLandmarkerResult) -> list[str]:
        if not results.handedness:
            return []

        labels: list[str] = []
        for categories in results.handedness:
            if categories:
                labels.append(categories[0].category_name or "Unknown")
            else:
                labels.append("Unknown")
        return labels

"""Webcam capture wrapper."""

from __future__ import annotations

import sys

import cv2

DEFAULT_WIDTH = 1280
DEFAULT_HEIGHT = 720


class CameraCapture:
    """Wrap OpenCV VideoCapture with configurable resolution."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
    ) -> None:
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        self._cap = cv2.VideoCapture(camera_index, backend)
        if not self._cap.isOpened():
            raise RuntimeError(
                f"Could not open camera at index {camera_index}. "
                "Check that a webcam is connected and not in use by another app."
            )

        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)

        self.width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    def read(self) -> tuple[bool, object]:
        """Return the next frame as (success, frame)."""
        return self._cap.read()

    def release(self) -> None:
        """Release the camera device."""
        self._cap.release()

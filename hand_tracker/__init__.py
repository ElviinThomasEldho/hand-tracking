"""Modular hand tracking using OpenCV and MediaPipe."""

from hand_tracker.app import run
from hand_tracker.hands import HandResult

__all__ = ["HandResult", "run"]

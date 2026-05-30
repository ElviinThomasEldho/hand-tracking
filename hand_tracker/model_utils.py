"""Download and cache the MediaPipe hand landmarker model."""

from __future__ import annotations

import urllib.request
from pathlib import Path

MODEL_URLS = {
    0: "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
    1: "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
}

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"


def get_model_path(complexity: int = 0) -> Path:
    """Return the path to the hand landmarker model, downloading it if needed."""
    model_key = 1 if complexity else 0
    model_path = MODEL_DIR / f"hand_landmarker_{model_key}.task"

    if model_path.exists():
        return model_path

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    url = MODEL_URLS[model_key]
    print(f"Downloading hand landmarker model to {model_path}...")
    urllib.request.urlretrieve(url, model_path)
    return model_path

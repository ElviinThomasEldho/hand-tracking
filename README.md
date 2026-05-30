# Hand Tracking

Control your computer with hand gestures. Real-time hand tracking from a webcam using **OpenCV**, **MediaPipe**, and **PyAutoGUI** — move the cursor, click, scroll, switch windows, and close apps without touching the mouse.

![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey.svg)

## Features

- Up to **two hands** tracked with skeleton overlay and FPS counter
- **Right hand:** cursor, clicks, scroll, close window
- **Left hand:** Alt+Tab window cycling (double pinch + hold)
- Borderless **windowed fullscreen** display (default) or small `--windowed` mode
- Optional **desktop overlay** for thumb/cursor markers
- **Live tuning** of detection and smoothing from the keyboard

## Quick start

### Requirements

- Python 3.10+
- Webcam
- Windows (for cursor / window control)

### Setup

```bash
cd "Hand Tracking"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On first run, the hand landmarker model (~3 MB) downloads automatically into `models/`.

### Run

```bash
.venv\Scripts\python.exe main.py
```

Press **q** or **Esc** to quit.

| Flag | Description |
|------|-------------|
| `--windowed` | Small resizable window instead of borderless fullscreen |
| `--no-mouse` | Tracking only — no cursor control |
| `--no-screen-overlay` | Disable desktop thumb/cursor overlay |
| `--control-hand Right` | Control hand (default: Right; left hand = window switch only) |
| `--width 640 --height 480` | Lower resolution for better FPS |

See `python main.py --help` for all options.

## Gesture summary

| Hand | Gesture | Action |
|------|---------|--------|
| **Right** | Thumb tip | Move cursor |
| **Right** | 2× thumb–index pinch | Single click |
| **Right** | Thumb + index + middle pinch | Double click |
| **Right** | Pinch hold + move up/down | Scroll |
| **Right** | Fist hold (~0.15s) | Close focused window |
| **Left** | Double pinch + hold | Alt+Tab cycle (Tab every 1.5s) |

**Full guide:** [docs/HAND_TRACKING.md](docs/HAND_TRACKING.md) — pipeline architecture, gesture details, HUD, fine tuning, and troubleshooting.

## Project structure

```
hand_tracker/
├── app.py             # CLI + main loop
├── camera.py          # Webcam capture
├── hands.py           # MediaPipe Hand Landmarker
├── gestures.py        # Gesture detection
├── virtual_mouse.py   # Cursor + OS actions
├── window_actions.py  # Close / Alt+Tab (Windows)
├── overlay.py         # Visual overlay + HUD
├── screen_overlay.py  # Desktop overlay
├── smoothing.py       # Cursor smoothing
├── coords.py          # Coordinate mapping
├── tuning.py          # Live tuning keys
└── model_utils.py     # Model download
docs/
└── HAND_TRACKING.md   # How it works + gesture guide
main.py
requirements.txt
```

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `mediapipe` has no attribute `solutions` | Use `.venv\Scripts\python.exe main.py` |
| Camera won't open | Close other apps using the webcam; try `--camera 1` |
| Stuck Alt after window switch | Run `release_stuck_modifiers()` — see [docs/HAND_TRACKING.md](docs/HAND_TRACKING.md) |
| Git Bash activation broken | Run `.venv/Scripts/python.exe main.py` directly |

## License

MIT — use and modify freely.

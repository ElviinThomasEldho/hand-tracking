# Hand Tracking — How It Works & Gesture Guide

This document explains the pipeline from webcam to OS control, and how to use every gesture.

## Overview

The app runs a real-time loop:

1. **Capture** a frame from the webcam (`camera.py`)
2. **Detect** hand landmarks with MediaPipe Hand Landmarker (`hands.py`)
3. **Interpret** gestures from landmark geometry (`gestures.py`)
4. **Control** the cursor and OS via PyAutoGUI and Win32 APIs (`virtual_mouse.py`, `window_actions.py`)
5. **Draw** skeleton overlays, FPS, and status text (`overlay.py`, optional `screen_overlay.py`)

Each hand returns **21 landmarks** (pixel coordinates) plus a **handedness** label (`Left` / `Right`).

```
Webcam → MediaPipe → Gesture logic → PyAutoGUI / Win32 → Desktop
              ↓
         OpenCV overlay (mirror view)
```

## Hand roles

| Hand | Role |
|------|------|
| **Right** (default control hand) | Cursor, clicks, scroll, close window |
| **Left** | Window switching only (Alt+Tab cycle) |

The control hand is fixed to **right** by default (`--control-hand Right`). The left hand is **not** used as a cursor fallback — only for window cycling.

Both hands can appear in frame at once. MediaPipe tracks up to **2 hands** (`--max-hands 2`).

## Cursor mapping

- The **thumb tip** (landmark 4) drives cursor position.
- Camera coordinates are mapped to screen coordinates with a configurable **active margin** (default 6% inset on each edge), so the full hand range covers the usable desktop area.
- A **One Euro filter**, dead zone, EMA, and max-step limiter smooth movement and reduce jitter (`smoothing.py`).

While building a **click sequence** (see below), the cursor **freezes** until you complete the sequence or it times out (~0.7s).

## Gesture detection basics

### Pinch (thumb + index)

Distance between thumb tip and index tip, normalized by hand size (wrist to middle knuckle). If the ratio is below **0.45**, the hand is pinching.

### Triple pinch (thumb + index + middle)

Thumb–index pinch **and** thumb–middle distance below the same threshold. Used for double-click on the control hand.

### Fist

All four fingers curled toward the palm, thumb near the palm, and **not** pinching.

---

## Gesture guide — Right hand (control)

| Gesture | How to perform | Action |
|---------|----------------|--------|
| **Move cursor** | Point with thumb; keep hand in view | Moves the system cursor |
| **Single click** | Pinch thumb+index **twice** quickly (within ~0.7s) | Left click on 2nd pinch start |
| **Double click** | Pinch **thumb + index + middle** together | Double click when the three-finger pinch starts |
| **Scroll** | Pinch thumb+index, **hold ~0.08s**, move hand **up/down** | Scroll (inverted: move up = scroll down) |
| **Close window** | Make a **fist**, hold ~0.15s | Closes the focused window (like clicking ✕). Hand Tracking itself is protected. |

### Click sequence details

- **One pinch alone** does not click.
- **Two pinches** in quick succession → single click.
- **Three-finger pinch** → double click (separate from the two-pinch sequence).

During pinch sequences, the cursor stays fixed until the sequence completes or times out.

### Scroll details

- Only **thumb + index** pinch counts for scroll (not triple pinch).
- Cursor does not move while scrolling.
- Scroll speed can be tuned live (see Fine tuning below).

---

## Gesture guide — Left hand (window switch)

| Gesture | How to perform | Action |
|---------|----------------|--------|
| **Cycle windows** | Pinch thumb+index **twice** quickly, then **keep pinching** | Starts **Alt+Tab** mode |

While holding the pinch after the double pinch:

1. **Alt is held down** (Windows task switcher)
2. **Tab is sent immediately** when the hold starts
3. **Tab every 1.5 seconds** while you keep pinching
4. **Release pinch** → Alt is released and the highlighted window is selected

The Hand Tracking window is excluded from Alt+Tab cycling logic where possible.

---

## On-screen feedback (HUD)

Status text in the camera window shows the active mode, for example:

- `Cursor: ON (right thumb)`
- `Pinch again (2x = click)`
- `TRIPLE PINCH - double click`
- `SCROLL - move up/down`
- `FIST - close window`
- `left: Alt+Tab cycling (every 1.5s)`
- `CYCLE WINDOW` — switch just happened
- `CLICK` / `DOUBLE CLICK` / `CLOSE`

Landmark markers:

- **T** (cyan) — thumb tip (cursor anchor)
- **I** (gray) — index tip
- Orange circle — smoothed cursor position on the preview

---

## Fine tuning (live)

Click the **Hand Tracking** window so it has keyboard focus, then use:

| Key | Parameter |
|-----|-----------|
| `A` / `Shift+A` | Active margin (cursor mapping area) |
| `D` / `Shift+D` | Detection confidence |
| `T` / `Shift+T` | Tracking confidence |
| `C` / `Shift+C` | Smooth cutoff |
| `B` / `Shift+B` | Smooth beta |
| `Z` / `Shift+Z` | Dead zone |
| `E` / `Shift+E` | EMA alpha |
| `M` / `Shift+M` | Max cursor step |

Lowercase decreases; `Shift+key` increases.

---

## Architecture reference

```
hand_tracker/
├── camera.py          # Webcam capture (OpenCV)
├── hands.py           # MediaPipe HandLandmarker wrapper
├── gestures.py        # Pinch, fist, scroll, click detectors
├── coords.py          # Frame ↔ screen coordinate mapping
├── smoothing.py       # Cursor One Euro + EMA smoother
├── virtual_mouse.py   # Maps hands → cursor + gestures
├── window_actions.py  # Close window, Alt+Tab cycle (Windows)
├── overlay.py         # Skeleton, FPS, HUD
├── screen_overlay.py  # Optional desktop thumb/cursor overlay
├── tuning.py          # Live parameter adjustment
├── model_utils.py     # Downloads hand landmarker model
└── app.py             # CLI, main loop, window setup
main.py                # Entry point
```

## MediaPipe landmarks (quick reference)

| Index | Landmark |
|-------|----------|
| 0 | Wrist |
| 4 | Thumb tip |
| 8 | Index tip |
| 12 | Middle tip |
| 16 | Ring tip |
| 20 | Pinky tip |

Full diagram: [MediaPipe Hands documentation](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker)

---

## Safety & troubleshooting

- **PyAutoGUI failsafe:** Move the real mouse to any **screen corner** to abort.
- **Stuck Alt key** after window cycling:
  ```bash
  .venv/Scripts/python.exe -c "from hand_tracker.window_actions import release_stuck_modifiers; release_stuck_modifiers()"
  ```
- **Window switch only cycles apps**, not browser tabs inside one window (same as Alt+Tab).
- **Low FPS:** Lower resolution (`--width 640 --height 480`) or disable overlays (`--no-overlay`, `--no-screen-overlay`).
- **Wrong Python / MediaPipe errors:** Always run with `.venv/Scripts/python.exe main.py`.

## Platform notes

- **Virtual mouse and window actions** are implemented for **Windows** (Win32, PyAutoGUI).
- Camera preview and hand detection work on other platforms; OS control features may not.

"""Application entry point and main loop."""

from __future__ import annotations

import argparse
import sys

import cv2
import numpy as np

from hand_tracker.camera import DEFAULT_HEIGHT, DEFAULT_WIDTH, CameraCapture
from hand_tracker.hands import HandDetector
from hand_tracker.overlay import OverlayRenderer
from hand_tracker.screen_overlay import ScreenOverlay
from hand_tracker.tuning import TuningParams
from hand_tracker.virtual_mouse import VirtualMouseController
from hand_tracker.window_actions import release_stuck_modifiers

WINDOW_NAME = "Hand Tracking"


def get_screen_size() -> tuple[int, int]:
    """Return primary monitor width and height in pixels."""
    if sys.platform == "win32":
        import ctypes

        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    return DEFAULT_WIDTH, DEFAULT_HEIGHT


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Real-time hand tracking with MediaPipe.")
    parser.add_argument("--camera", type=int, default=0, help="Camera device index.")
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH, help="Capture width in pixels.")
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT, help="Capture height in pixels.")
    parser.add_argument("--max-hands", type=int, default=2, help="Maximum hands to detect.")
    parser.add_argument(
        "--complexity",
        type=int,
        choices=(0, 1),
        default=0,
        help="Model complexity: 0 is fastest, 1 is more accurate.",
    )
    parser.add_argument(
        "--det",
        type=float,
        default=0.5,
        help="Minimum hand detection confidence.",
    )
    parser.add_argument(
        "--track",
        type=float,
        default=0.5,
        help="Minimum hand tracking confidence.",
    )
    parser.add_argument(
        "--no-flip",
        action="store_true",
        help="Disable horizontal mirror flip for the display.",
    )
    parser.add_argument(
        "--no-overlay",
        action="store_true",
        help="Disable skeleton and label drawing.",
    )
    parser.add_argument(
        "--windowed",
        action="store_true",
        help="Run in a small resizable window instead of borderless windowed fullscreen.",
    )
    parser.add_argument(
        "--no-mouse",
        action="store_true",
        help="Disable virtual mouse and gesture click control.",
    )
    parser.add_argument(
        "--control-hand",
        choices=("Left", "Right"),
        default="Right",
        help="Preferred hand for cursor control; uses the other hand if not visible (default: Right).",
    )
    parser.add_argument(
        "--no-screen-overlay",
        action="store_true",
        help="Disable the fullscreen desktop thumb/cursor overlay.",
    )
    return parser


def _apply_tuning(
    tuning: TuningParams,
    detector: HandDetector,
    mouse_controller: VirtualMouseController | None,
) -> None:
    detector.configure(
        min_detection_confidence=tuning.det,
        min_tracking_confidence=tuning.track,
    )
    if mouse_controller is not None:
        mouse_controller.apply_smoothing(
            smooth_min_cutoff=tuning.smooth_min_cutoff,
            smooth_beta=tuning.smooth_beta,
            dead_zone=tuning.dead_zone,
            ema_alpha=tuning.ema_alpha,
            max_step=tuning.max_step,
        )


def _handle_keys(
    tuning: TuningParams,
    detector: HandDetector,
    mouse_controller: VirtualMouseController | None,
    *,
    wait_ms: int = 1,
) -> bool:
    """Read keyboard input after imshow; must run while the OpenCV window is focused."""
    quit_requested = False
    pending: list[int] = []

    raw = cv2.waitKey(wait_ms)
    if raw not in (-1, 255):
        pending.append(raw)

    poll = getattr(cv2, "pollKey", None)
    if poll is not None:
        while True:
            extra = poll()
            if extra in (-1, 255):
                break
            pending.append(extra)

    for raw in pending:
        key = raw & 0xFF
        if key in (ord("q"), 27):
            return True
        if tuning.handle_key(key):
            _apply_tuning(tuning, detector, mouse_controller)

    return quit_requested


def _get_window_handle() -> int | None:
    """Return the HWND for the OpenCV camera window on Windows."""
    if sys.platform != "win32":
        return None

    import ctypes

    hwnd = ctypes.windll.user32.FindWindowW(None, WINDOW_NAME)
    return int(hwnd) if hwnd else None


def _get_work_area() -> tuple[int, int, int, int]:
    """Return left, top, width, height for the usable desktop area."""
    if sys.platform == "win32":
        import ctypes

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        rect = RECT()
        if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
            return (
                rect.left,
                rect.top,
                rect.right - rect.left,
                rect.bottom - rect.top,
            )

    screen_width, screen_height = get_screen_size()
    return 0, 0, screen_width, screen_height


def _setup_windowed_fullscreen(screen_width: int, screen_height: int) -> tuple[int, int]:
    """Show a borderless window that covers the desktop work area."""
    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(WINDOW_NAME, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_NORMAL)

    area_x, area_y, area_width, area_height = _get_work_area()
    cv2.resizeWindow(WINDOW_NAME, area_width, area_height)
    cv2.moveWindow(WINDOW_NAME, area_x, area_y)
    cv2.imshow(WINDOW_NAME, np.zeros((area_height, area_width, 3), dtype=np.uint8))
    cv2.waitKey(1)

    if sys.platform == "win32":
        import ctypes

        hwnd = _get_window_handle()
        if hwnd:
            gwl_style = -16
            ws_caption = 0x00C00000
            ws_thickframe = 0x00040000
            ws_minimizebox = 0x00020000
            ws_maximizebox = 0x00010000
            ws_sysmenu = 0x00080000
            styles = ctypes.windll.user32.GetWindowLongW(hwnd, gwl_style)
            ctypes.windll.user32.SetWindowLongW(
                hwnd,
                gwl_style,
                styles
                & ~(
                    ws_caption
                    | ws_thickframe
                    | ws_minimizebox
                    | ws_maximizebox
                    | ws_sysmenu
                ),
            )
            swp_framechanged = 0x0020
            swp_showwindow = 0x0040
            ctypes.windll.user32.SetWindowPos(
                hwnd,
                0,
                area_x,
                area_y,
                area_width,
                area_height,
                swp_framechanged | swp_showwindow,
            )

    return area_width, area_height


def _setup_windowed(camera_width: int, camera_height: int) -> tuple[int, int]:
    """Show a normal resizable window at camera resolution."""
    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(WINDOW_NAME, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW_NAME, camera_width, camera_height)
    return camera_width, camera_height


def _focus_camera_window() -> None:
    """Return keyboard focus to the OpenCV window on Windows."""
    if sys.platform != "win32":
        return

    hwnd = _get_window_handle()
    if hwnd:
        import ctypes

        ctypes.windll.user32.SetForegroundWindow(hwnd)


def run(args: argparse.Namespace | None = None) -> int:
    """Run the hand tracking loop."""
    parsed_args = args or build_parser().parse_args()
    release_stuck_modifiers()

    try:
        camera = CameraCapture(
            camera_index=parsed_args.camera,
            width=parsed_args.width,
            height=parsed_args.height,
        )
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1

    detector = HandDetector(
        max_hands=parsed_args.max_hands,
        model_complexity=parsed_args.complexity,
        min_detection_confidence=parsed_args.det,
        min_tracking_confidence=parsed_args.track,
    )
    renderer = OverlayRenderer()
    tuning = TuningParams.from_cli(parsed_args.det, parsed_args.track)
    windowed_fullscreen = not parsed_args.windowed
    screen_width, screen_height = get_screen_size()
    mirror = not parsed_args.no_flip
    mouse_enabled = not parsed_args.no_mouse
    mouse_controller = (
        VirtualMouseController(
            control_hand=parsed_args.control_hand,
            smooth_min_cutoff=tuning.smooth_min_cutoff,
            smooth_beta=tuning.smooth_beta,
            dead_zone=tuning.dead_zone,
            ema_alpha=tuning.ema_alpha,
            max_step=tuning.max_step,
        )
        if mouse_enabled
        else None
    )
    screen_overlay = None
    if mouse_enabled and not parsed_args.no_screen_overlay and mouse_controller is not None:
        overlay_w, overlay_h = mouse_controller.screen_size
        screen_overlay = ScreenOverlay(overlay_w, overlay_h)
        print("Desktop overlay: ON (thumb/index markers on screen)")
        _focus_camera_window()

    print(f"Camera resolution: {camera.width}x{camera.height}")
    if mouse_enabled and mouse_controller is not None:
        mouse_screen_w, mouse_screen_h = mouse_controller.screen_size
        print(f"Cursor screen: {mouse_screen_w}x{mouse_screen_h}")
    elif windowed_fullscreen:
        print(f"Display: windowed fullscreen ({screen_width}x{screen_height})")
    if mouse_enabled:
        print(
            "Virtual mouse: ON (right hand = cursor/click/scroll/close; "
            "left hand = double pinch and hold to Alt+Tab cycle windows every 1.5s; "
            "right: 2x thumb-index pinch = click, thumb+index+middle pinch = double-click, "
            "pinch hold + move = scroll, fist = close window)"
        )
    print("Fine tuning: click the Hand Tracking window, then use d/t/c/b/z/e/m/a (Shift = increase)")
    if windowed_fullscreen:
        display_width, display_height = _setup_windowed_fullscreen(screen_width, screen_height)
    else:
        display_width, display_height = _setup_windowed(camera.width, camera.height)
    _focus_camera_window()

    try:
        while True:
            success, frame = camera.read()
            if not success:
                print("Failed to read frame from camera.", file=sys.stderr)
                break

            hands = detector.detect(frame)

            mouse_state = None
            if mouse_controller is not None:
                mouse_state = mouse_controller.update(
                    hands,
                    camera.width,
                    camera.height,
                    mirror=mirror,
                    active_margin=tuning.active_margin,
                )
                if screen_overlay is not None:
                    screen_overlay.update(mouse_state)

            display_frame = renderer.render(
                frame,
                hands,
                flip=mirror,
                draw_overlay=not parsed_args.no_overlay,
                mouse_state=mouse_state,
                tuning=tuning,
            )

            if windowed_fullscreen:
                display_frame = cv2.resize(
                    display_frame,
                    (display_width, display_height),
                    interpolation=cv2.INTER_LINEAR,
                )

            cv2.imshow(WINDOW_NAME, display_frame)

            if _handle_keys(tuning, detector, mouse_controller):
                break
    finally:
        if screen_overlay is not None:
            screen_overlay.close()
        camera.release()
        detector.close()
        cv2.destroyAllWindows()
        release_stuck_modifiers()

    return 0


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()

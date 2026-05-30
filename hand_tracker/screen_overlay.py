"""Fullscreen desktop overlay for hand tracking markers."""

from __future__ import annotations

import sys
import tkinter as tk

from hand_tracker.gestures import MouseControlState

_TRANSPARENT_COLOR = "#010101"


class ScreenOverlay:
    """Transparent, click-through overlay drawn on top of the desktop."""

    def __init__(self, screen_width: int, screen_height: int) -> None:
        self._screen_width = screen_width
        self._screen_height = screen_height

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.geometry(f"{screen_width}x{screen_height}+0+0")
        self.root.attributes("-topmost", True)
        self.root.config(bg=_TRANSPARENT_COLOR)
        self.root.attributes("-transparentcolor", _TRANSPARENT_COLOR)

        self.canvas = tk.Canvas(
            self.root,
            width=screen_width,
            height=screen_height,
            bg=_TRANSPARENT_COLOR,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        if sys.platform == "win32":
            self._enable_click_through()

        self._frame_counter = 0
        self.root.update()

    def update(self, mouse_state: MouseControlState | None) -> None:
        """Redraw desktop markers for the current control state."""
        self._frame_counter += 1
        self.canvas.delete("all")

        if mouse_state is None or not mouse_state.active:
            if self._frame_counter % 3 == 0:
                self.root.update_idletasks()
            return

        if mouse_state.index_screen is not None:
            self._draw_marker(
                mouse_state.index_screen,
                label="I",
                color="#C8C8C8",
                radius=10,
            )

        if mouse_state.thumb_screen is not None:
            thumb_color = "#00DCFF"
            thumb_radius = 14
            if mouse_state.pinching:
                thumb_color = "#FF0000" if mouse_state.clicked else "#FF8800"
                thumb_radius = 18
            self._draw_marker(
                mouse_state.thumb_screen,
                label="T",
                color=thumb_color,
                radius=thumb_radius,
            )

        if (
            mouse_state.index_screen is not None
            and mouse_state.thumb_screen is not None
        ):
            self.canvas.create_line(
                mouse_state.index_screen[0],
                mouse_state.index_screen[1],
                mouse_state.thumb_screen[0],
                mouse_state.thumb_screen[1],
                fill="#808080",
                width=1,
            )

        if mouse_state.cursor_screen is not None:
            cursor_color = "#FF0000" if mouse_state.clicked else "#FF8800"
            cx, cy = mouse_state.cursor_screen
            cursor_radius = 10 if mouse_state.pinching else 8
            self.canvas.create_oval(
                cx - cursor_radius,
                cy - cursor_radius,
                cx + cursor_radius,
                cy + cursor_radius,
                outline=cursor_color,
                width=2,
            )
            anchor = mouse_state.thumb_screen
            if anchor is not None:
                self.canvas.create_line(
                    anchor[0],
                    anchor[1],
                    cx,
                    cy,
                    fill=cursor_color,
                    width=1,
                )

        if self._frame_counter % 2 == 0:
            self.root.update_idletasks()
            self.root.update()

    def close(self) -> None:
        """Destroy the overlay window."""
        self.root.destroy()

    def _draw_marker(
        self,
        point: tuple[int, int],
        *,
        label: str,
        color: str,
        radius: int,
    ) -> None:
        x, y = point
        self.canvas.create_oval(
            x - radius,
            y - radius,
            x + radius,
            y + radius,
            outline=color,
            width=2,
        )
        self.canvas.create_text(
            x,
            y,
            text=label,
            fill=color,
            font=("Segoe UI", 9, "bold"),
        )

    def _enable_click_through(self) -> None:
        import ctypes

        hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
        gwl_exstyle = -20
        ws_ex_layered = 0x00080000
        ws_ex_transparent = 0x00000020
        ws_ex_topmost = 0x00000008
        ws_ex_noactivate = 0x08000000
        styles = ctypes.windll.user32.GetWindowLongW(hwnd, gwl_exstyle)
        ctypes.windll.user32.SetWindowLongW(
            hwnd,
            gwl_exstyle,
            styles | ws_ex_layered | ws_ex_transparent | ws_ex_topmost | ws_ex_noactivate,
        )

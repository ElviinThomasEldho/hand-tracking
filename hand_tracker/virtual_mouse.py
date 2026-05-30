"""Map hand landmarks to system cursor movement and clicks."""

from __future__ import annotations

from hand_tracker.coords import frame_to_screen, screen_to_frame
from hand_tracker.gestures import (
    INDEX_TIP,
    MultiPinchDetector,
    DoublePinchHoldCycleDetector,
    FistGestureDetector,
    MouseControlState,
    PinchScrollTracker,
    TriplePinchDetector,
    alternate_hand,
    find_control_hand,
    find_hand,
    get_cursor_anchor,
    is_fist,
    is_pinching,
    is_triple_pinch,
)
from hand_tracker.hands import HandResult
from hand_tracker.smoothing import CursorSmoother
from hand_tracker.window_actions import (
    alt_tab_cycle_step,
    close_focused_window,
    end_alt_tab_cycle,
    start_alt_tab_cycle,
)


def _get_pyautogui():
    try:
        import pyautogui
    except ModuleNotFoundError as error:
        raise ModuleNotFoundError(
            "pyautogui is required for virtual mouse control. Install dependencies with:\n"
            "  .venv/Scripts/pip install -r requirements.txt\n"
            "Then run with the project venv:\n"
            "  .venv/Scripts/python.exe main.py"
        ) from error

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0
    return pyautogui


def _to_screen_point(
    frame_point: tuple[int, int],
    frame_width: int,
    frame_height: int,
    screen_width: int,
    screen_height: int,
    *,
    margin: float,
) -> tuple[int, int]:
    screen_x, screen_y = frame_to_screen(
        float(frame_point[0]),
        float(frame_point[1]),
        frame_width,
        frame_height,
        screen_width,
        screen_height,
        margin=margin,
    )
    screen_x = max(0.0, min(screen_width - 1, screen_x))
    screen_y = max(0.0, min(screen_height - 1, screen_y))
    return int(screen_x), int(screen_y)


class VirtualMouseController:
    """Move the OS cursor with a hand thumb tip; gestures for click and window control."""

    def __init__(
        self,
        *,
        control_hand: str = "Right",
        smooth_min_cutoff: float = 1.1,
        smooth_beta: float = 0.08,
        dead_zone: float = 3.0,
        ema_alpha: float = 0.65,
        max_step: float = 80.0,
        pinch_threshold: float = 0.45,
        double_pinch_interval: float = 0.7,
        click_cooldown: float = 0.35,
        fist_hold_time: float = 0.15,
        close_cooldown: float = 1.0,
        switch_cycle_interval: float = 1.5,
        scroll_hold_time: float = 0.08,
        scroll_pixels_per_tick: float = 1.2,
        scroll_tick_multiplier: int = 2,
    ) -> None:
        pyautogui = _get_pyautogui()
        self._pyautogui = pyautogui
        self._screen_width, self._screen_height = pyautogui.size()
        self._control_hand = control_hand
        self._modifier_hand = alternate_hand(control_hand)
        self._pinch_threshold = pinch_threshold
        self._click_cooldown = click_cooldown
        self._close_cooldown = close_cooldown
        self._switch_cycle_interval = switch_cycle_interval
        self._pinch_detector = MultiPinchDetector(max_interval=double_pinch_interval)
        self._triple_pinch_detector = TriplePinchDetector()
        self._modifier_cycle_detector = DoublePinchHoldCycleDetector(
            max_interval=double_pinch_interval,
            cycle_interval=switch_cycle_interval,
        )
        self._fist_detector = FistGestureDetector(hold_time=fist_hold_time)
        self._scroll_tick_multiplier = scroll_tick_multiplier
        self._scroll_tracker = PinchScrollTracker(
            hold_time=scroll_hold_time,
            dead_zone=1.5,
            pixels_per_tick=scroll_pixels_per_tick,
        )
        self._smoother = CursorSmoother(
            min_cutoff=smooth_min_cutoff,
            beta=smooth_beta,
            dead_zone=dead_zone,
            ema_alpha=ema_alpha,
            max_step=max_step,
        )
        self._last_click_time = 0.0
        self._single_click_flash_until = 0.0
        self._double_click_flash_until = 0.0
        self._last_close_time = 0.0
        self._close_flash_until = 0.0
        self._switch_flash_until = 0.0
        self._scroll_flash_until = 0.0
        self._active_hand: str | None = None
        self._modifier_visible = False
        self._alt_tab_cycle_active = False
        pos = pyautogui.position()
        self._last_cursor = (int(pos.x), int(pos.y))
        self._frozen_cursor: tuple[int, int] | None = None

    def apply_smoothing(
        self,
        *,
        smooth_min_cutoff: float,
        smooth_beta: float,
        dead_zone: float,
        ema_alpha: float,
        max_step: float,
    ) -> None:
        """Apply live smoothing parameter updates."""
        self._smoother.apply_settings(
            min_cutoff=smooth_min_cutoff,
            beta=smooth_beta,
            dead_zone=dead_zone,
            ema_alpha=ema_alpha,
            max_step=max_step,
        )

    @property
    def screen_size(self) -> tuple[int, int]:
        return self._screen_width, self._screen_height

    def _set_active_hand(self, handedness: str | None) -> None:
        if handedness == self._active_hand:
            return
        self._active_hand = handedness
        self._pinch_detector.reset()
        self._triple_pinch_detector.reset()
        self._fist_detector.reset()
        self._scroll_tracker.reset()
        self._smoother.reset()
        self._frozen_cursor = None

    def _unfreeze_cursor(self, screen_x: float, screen_y: float) -> None:
        if self._frozen_cursor is None:
            return
        self._frozen_cursor = None
        self._smoother.sync(float(self._last_cursor[0]), float(self._last_cursor[1]))
        self._last_cursor = self._smoother.smooth(screen_x, screen_y)

    def _fire_single_click(self, now: float) -> bool:
        if now - self._last_click_time < self._click_cooldown:
            return False
        self._pyautogui.click()
        self._last_click_time = now
        self._single_click_flash_until = now + 0.35
        return True

    def _fire_double_click(self, now: float) -> bool:
        if now - self._last_click_time < self._click_cooldown:
            return False
        self._pyautogui.doubleClick()
        self._last_click_time = now
        self._double_click_flash_until = now + 0.4
        return True

    def _stop_alt_tab_cycle(self) -> None:
        if self._alt_tab_cycle_active:
            end_alt_tab_cycle()
            self._alt_tab_cycle_active = False

    def _update_modifier_hand(
        self,
        hands: list[HandResult],
        now: float,
    ) -> tuple[bool, bool, int, bool]:
        """Left/off hand: double pinch + hold cycles windows via Alt+Tab."""
        modifier = find_hand(hands, self._modifier_hand)
        modifier_visible = modifier is not None and len(modifier.landmarks) > INDEX_TIP
        if modifier_visible != self._modifier_visible:
            self._modifier_cycle_detector.reset()
            self._stop_alt_tab_cycle()
        self._modifier_visible = modifier_visible

        if not modifier_visible:
            return False, False, 0, False

        modifier_pinching = is_pinching(modifier, self._pinch_threshold)
        should_cycle, session_started = self._modifier_cycle_detector.update(modifier_pinching, now)
        modifier_pinch_count = self._modifier_cycle_detector.pinch_count
        modifier_cycling = self._modifier_cycle_detector.cycling

        switched = False
        if session_started:
            if start_alt_tab_cycle():
                self._alt_tab_cycle_active = True
                self._switch_flash_until = now + 0.4
                switched = True

        if should_cycle and self._alt_tab_cycle_active:
            if alt_tab_cycle_step():
                self._switch_flash_until = now + 0.4
                switched = True

        if not modifier_cycling:
            self._stop_alt_tab_cycle()

        return switched, modifier_pinching, modifier_pinch_count, modifier_cycling

    def update(
        self,
        hands: list[HandResult],
        frame_width: int,
        frame_height: int,
        *,
        mirror: bool = True,
        active_margin: float = 0.06,
    ) -> MouseControlState:
        """Update cursor position and detect pinch / fist gestures."""
        import time

        pyautogui = self._pyautogui
        now = time.time()

        modifier_switched, modifier_pinching, modifier_pinch_count, modifier_cycling = (
            self._update_modifier_hand(hands, now)
        )

        hand = find_control_hand(hands, self._control_hand, allow_fallback=False)
        if hand is None or len(hand.landmarks) <= INDEX_TIP:
            self._set_active_hand(None)
            return MouseControlState(
                active=False,
                pinching=False,
                clicked=False,
                index_tip=None,
                thumb_tip=None,
                cursor_tip=None,
                index_screen=None,
                thumb_screen=None,
                cursor_screen=None,
                pinch_count=0,
                control_hand=None,
                fist=False,
                minimized=False,
                closed_window=False,
                modifier_hand=self._modifier_hand,
                modifier_pinching=modifier_pinching,
                modifier_pinch_count=modifier_pinch_count,
                modifier_cycling=modifier_cycling,
                switched_window=modifier_switched or now < self._switch_flash_until,
                single_clicked=False,
                double_clicked=False,
                scrolling=False,
                triple_pinching=False,
            )

        self._set_active_hand(hand.handedness)

        pinching = is_pinching(hand, self._pinch_threshold)
        triple_pinching = is_triple_pinch(hand, self._pinch_threshold)
        thumb_index_pinching = pinching and not triple_pinching
        fist = is_fist(hand, pinch_threshold=self._pinch_threshold)

        prev_pinch_count = self._pinch_detector.pinch_count
        pinch_single_click = self._pinch_detector.update(thumb_index_pinching)
        triple_pinch_click = self._triple_pinch_detector.update(triple_pinching)
        if prev_pinch_count == 0 and self._pinch_detector.pinch_count == 1:
            self._frozen_cursor = self._last_cursor

        fist_triggered = self._fist_detector.update(fist)
        closed_window = False
        single_clicked = False
        double_clicked = False
        scrolling = False

        frame_anchor_x, frame_anchor_y, index_tip, thumb_tip = get_cursor_anchor(
            hand,
            frame_width,
            mirror=mirror,
        )

        scroll_ticks = self._scroll_tracker.update(thumb_index_pinching, frame_anchor_y, now)
        scrolling = self._scroll_tracker.scrolling
        if scroll_ticks:
            pyautogui.scroll(scroll_ticks * self._scroll_tick_multiplier)
            self._scroll_flash_until = now + 0.2

        screen_x, screen_y = frame_to_screen(
            frame_anchor_x,
            frame_anchor_y,
            frame_width,
            frame_height,
            self._screen_width,
            self._screen_height,
            margin=active_margin,
        )
        screen_x = max(0.0, min(self._screen_width - 1, screen_x))
        screen_y = max(0.0, min(self._screen_height - 1, screen_y))

        if pinch_single_click or triple_pinch_click:
            self._unfreeze_cursor(screen_x, screen_y)
        elif self._frozen_cursor is not None and not self._pinch_detector.sequence_active:
            self._unfreeze_cursor(screen_x, screen_y)

        if self._frozen_cursor is not None:
            cursor_x, cursor_y = self._frozen_cursor
        else:
            cursor_x, cursor_y = self._smoother.smooth(screen_x, screen_y)
            self._last_cursor = (cursor_x, cursor_y)

        if self._frozen_cursor is not None or not scrolling:
            pyautogui.moveTo(cursor_x, cursor_y)

        if triple_pinch_click:
            double_clicked = self._fire_double_click(now)
        elif pinch_single_click:
            single_clicked = self._fire_single_click(now)

        if fist_triggered and now - self._last_close_time >= self._close_cooldown:
            if close_focused_window():
                closed_window = True
                self._last_close_time = now
                self._close_flash_until = now + 0.4

        cursor_tip = screen_to_frame(
            cursor_x,
            cursor_y,
            frame_width,
            frame_height,
            self._screen_width,
            self._screen_height,
            margin=active_margin,
        )
        index_screen = _to_screen_point(
            index_tip,
            frame_width,
            frame_height,
            self._screen_width,
            self._screen_height,
            margin=active_margin,
        )
        thumb_screen = _to_screen_point(
            thumb_tip,
            frame_width,
            frame_height,
            self._screen_width,
            self._screen_height,
            margin=active_margin,
        )

        return MouseControlState(
            active=True,
            pinching=pinching,
            clicked=(
                single_clicked
                or double_clicked
                or now < self._single_click_flash_until
                or now < self._double_click_flash_until
            ),
            index_tip=index_tip,
            thumb_tip=thumb_tip,
            cursor_tip=cursor_tip,
            index_screen=index_screen,
            thumb_screen=thumb_screen,
            cursor_screen=(cursor_x, cursor_y),
            pinch_count=self._pinch_detector.pinch_count,
            control_hand=hand.handedness,
            fist=fist,
            minimized=False,
            closed_window=closed_window or now < self._close_flash_until,
            modifier_hand=self._modifier_hand,
            modifier_pinching=modifier_pinching,
            modifier_pinch_count=modifier_pinch_count,
            modifier_cycling=modifier_cycling,
            switched_window=modifier_switched or now < self._switch_flash_until,
            single_clicked=single_clicked or now < self._single_click_flash_until,
            double_clicked=double_clicked or now < self._double_click_flash_until,
            scrolling=scrolling or now < self._scroll_flash_until,
            triple_pinching=triple_pinching,
        )

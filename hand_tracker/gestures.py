"""Gesture detection from hand landmarks."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from hand_tracker.hands import HandResult

THUMB_TIP = 4
INDEX_TIP = 8
WRIST = 0
MIDDLE_MCP = 9

INDEX_PIP = 6
INDEX_MCP = 5
MIDDLE_TIP = 12
MIDDLE_PIP = 10
RING_TIP = 16
RING_PIP = 14
RING_MCP = 13
PINKY_TIP = 20
PINKY_PIP = 18
PINKY_MCP = 17


@dataclass
class GestureState:
    """Current gesture state for the control hand."""

    hand: HandResult | None
    pinching: bool
    double_click: bool
    pinch_count: int


@dataclass
class MouseControlState:
    """Visual and logical state for cursor control."""

    active: bool
    pinching: bool
    clicked: bool
    index_tip: tuple[int, int] | None
    thumb_tip: tuple[int, int] | None
    cursor_tip: tuple[int, int] | None
    index_screen: tuple[int, int] | None
    thumb_screen: tuple[int, int] | None
    cursor_screen: tuple[int, int] | None
    pinch_count: int
    control_hand: str | None = None
    fist: bool = False
    minimized: bool = False
    closed_window: bool = False
    modifier_hand: str | None = None
    modifier_pinching: bool = False
    modifier_pinch_count: int = 0
    modifier_cycling: bool = False
    switched_window: bool = False
    single_clicked: bool = False
    double_clicked: bool = False
    scrolling: bool = False
    triple_pinching: bool = False


def find_hand(hands: list[HandResult], handedness: str = "Right") -> HandResult | None:
    """Return the first hand matching the given handedness label."""
    for hand in hands:
        if hand.handedness == handedness:
            return hand
    return None


def alternate_hand(handedness: str) -> str:
    """Return the opposite hand label."""
    return "Left" if handedness == "Right" else "Right"


def find_control_hand(
    hands: list[HandResult],
    preferred: str = "Right",
    *,
    allow_fallback: bool = True,
) -> HandResult | None:
    """Return the preferred control hand, or the other hand if it is not visible."""
    hand = find_hand(hands, preferred)
    if hand is not None:
        return hand
    if allow_fallback:
        return find_hand(hands, alternate_hand(preferred))
    return None


def _landmark_distance(a: tuple[int, int], b: tuple[int, int]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def hand_scale(hand: HandResult) -> float:
    """Estimate hand size using wrist-to-palm distance."""
    return _landmark_distance(hand.landmarks[WRIST], hand.landmarks[MIDDLE_MCP])


def is_pinching(hand: HandResult, threshold_ratio: float = 0.45) -> bool:
    """True when thumb and index fingertips are close together."""
    scale = hand_scale(hand)
    if scale <= 0:
        return False

    thumb_index_distance = _landmark_distance(
        hand.landmarks[THUMB_TIP],
        hand.landmarks[INDEX_TIP],
    )
    return thumb_index_distance / scale < threshold_ratio


def is_triple_pinch(hand: HandResult, threshold_ratio: float = 0.45) -> bool:
    """True when thumb, index, and middle fingertips are pinched together."""
    if len(hand.landmarks) <= MIDDLE_TIP:
        return False
    if not is_pinching(hand, threshold_ratio):
        return False

    scale = hand_scale(hand)
    if scale <= 0:
        return False

    thumb_middle_distance = _landmark_distance(
        hand.landmarks[THUMB_TIP],
        hand.landmarks[MIDDLE_TIP],
    )
    return thumb_middle_distance / scale < threshold_ratio


def _finger_curled(hand: HandResult, tip: int, pip: int, mcp: int) -> bool:
    """True when the fingertip is folded toward the palm."""
    tip_to_mcp = _landmark_distance(hand.landmarks[tip], hand.landmarks[mcp])
    pip_to_mcp = _landmark_distance(hand.landmarks[pip], hand.landmarks[mcp])
    return tip_to_mcp < pip_to_mcp * 1.05


def is_fist(hand: HandResult, *, pinch_threshold: float = 0.45) -> bool:
    """True when the hand is closed in a fist (all fingers curled)."""
    if is_pinching(hand, pinch_threshold):
        return False
    if len(hand.landmarks) <= PINKY_TIP:
        return False

    scale = hand_scale(hand)
    if scale <= 0:
        return False

    fingers_curled = (
        _finger_curled(hand, INDEX_TIP, INDEX_PIP, INDEX_MCP)
        and _finger_curled(hand, MIDDLE_TIP, MIDDLE_PIP, MIDDLE_MCP)
        and _finger_curled(hand, RING_TIP, RING_PIP, RING_MCP)
        and _finger_curled(hand, PINKY_TIP, PINKY_PIP, PINKY_MCP)
    )
    if not fingers_curled:
        return False

    thumb_tip = hand.landmarks[THUMB_TIP]
    index_mcp = hand.landmarks[INDEX_MCP]
    thumb_to_palm = _landmark_distance(thumb_tip, index_mcp) / scale
    return thumb_to_palm < 1.25


def _finger_extended(hand: HandResult, tip: int, pip: int, mcp: int) -> bool:
    """True when the fingertip is extended away from the palm."""
    tip_to_mcp = _landmark_distance(hand.landmarks[tip], hand.landmarks[mcp])
    pip_to_mcp = _landmark_distance(hand.landmarks[pip], hand.landmarks[mcp])
    return tip_to_mcp > pip_to_mcp * 1.05


def get_palm_center(
    hand: HandResult,
    frame_width: int,
    *,
    mirror: bool = True,
) -> tuple[float, float]:
    """Return the palm center in display frame coordinates."""
    wrist_x, wrist_y = hand.landmarks[WRIST]
    palm_x, palm_y = hand.landmarks[MIDDLE_MCP]
    center_x = (wrist_x + palm_x) / 2.0
    center_y = (wrist_y + palm_y) / 2.0
    if mirror:
        center_x = frame_width - 1 - center_x
    return center_x, center_y


def get_cursor_anchor(
    hand: HandResult,
    frame_width: int,
    *,
    mirror: bool = True,
) -> tuple[float, float, tuple[int, int], tuple[int, int]]:
    """Return frame coords for cursor control (thumb tip) plus index/thumb display points."""
    index_x, index_y = hand.landmarks[INDEX_TIP]
    thumb_x, thumb_y = hand.landmarks[THUMB_TIP]

    anchor_x = float(thumb_x)
    anchor_y = float(thumb_y)

    display_index_x = float(index_x)
    display_index_y = float(index_y)
    display_thumb_x = float(thumb_x)
    display_thumb_y = float(thumb_y)
    if mirror:
        anchor_x = frame_width - 1 - anchor_x
        display_index_x = frame_width - 1 - display_index_x
        display_thumb_x = frame_width - 1 - display_thumb_x

    index_tip = (int(display_index_x), int(display_index_y))
    thumb_tip = (int(display_thumb_x), int(display_thumb_y))
    return anchor_x, anchor_y, index_tip, thumb_tip


class MultiPinchDetector:
    """Detect pinch sequences: 2 thumb-index pinches = single click."""

    def __init__(self, max_interval: float = 0.7) -> None:
        self._max_interval = max_interval
        self._was_pinching = False
        self._sequence_count = 0
        self._last_pinch_start: float | None = None

    @property
    def pinch_count(self) -> int:
        return self._sequence_count

    @property
    def sequence_active(self) -> bool:
        return self._sequence_count > 0

    def reset(self) -> None:
        """Clear pinch timing state (e.g. when switching control hands)."""
        self._was_pinching = False
        self._sequence_count = 0
        self._last_pinch_start = None

    def update(self, pinching: bool) -> bool:
        """Return True when a second thumb-index pinch completes a single-click sequence."""
        now = time.time()
        single_click = False

        if self._last_pinch_start is not None and now - self._last_pinch_start > self._max_interval:
            self._sequence_count = 0
            self._last_pinch_start = None

        if pinching and not self._was_pinching:
            if (
                self._last_pinch_start is not None
                and now - self._last_pinch_start <= self._max_interval
            ):
                self._sequence_count += 1
            else:
                self._sequence_count = 1

            self._last_pinch_start = now

            if self._sequence_count == 2:
                single_click = True

        self._was_pinching = pinching
        return single_click


class DoublePinchHoldCycleDetector:
    """After a double thumb-index pinch, holding cycles an action every interval."""

    def __init__(self, *, max_interval: float = 0.7, cycle_interval: float = 1.5) -> None:
        self._pinch_detector = MultiPinchDetector(max_interval=max_interval)
        self._cycle_interval = cycle_interval
        self._cycling = False
        self._last_cycle_time = 0.0

    @property
    def pinch_count(self) -> int:
        return self._pinch_detector.pinch_count

    @property
    def cycling(self) -> bool:
        return self._cycling

    def reset(self) -> None:
        self._pinch_detector.reset()
        self._cycling = False
        self._last_cycle_time = 0.0

    def update(self, pinching: bool, now: float) -> tuple[bool, bool]:
        """Return (should_cycle, session_started) for Alt+Tab hold cycling."""
        should_cycle = False
        session_started = False
        double_pinch_complete = self._pinch_detector.update(pinching)

        if double_pinch_complete and pinching:
            self._cycling = True
            self._last_cycle_time = now
            session_started = True

        if not pinching:
            self._cycling = False

        if self._cycling and pinching and now - self._last_cycle_time >= self._cycle_interval:
            should_cycle = True
            self._last_cycle_time = now

        return should_cycle, session_started


class TriplePinchDetector:
    """Detect thumb + index + middle pinch for double click."""

    def __init__(self) -> None:
        self._was_triple_pinching = False

    def reset(self) -> None:
        self._was_triple_pinching = False

    def update(self, triple_pinching: bool) -> bool:
        """Return True once when a three-finger pinch begins."""
        triggered = triple_pinching and not self._was_triple_pinching
        self._was_triple_pinching = triple_pinching
        return triggered


# Backward-compatible alias
DoublePinchDetector = MultiPinchDetector


class FistGestureDetector:
    """Detect a held fist gesture once per closure."""

    def __init__(self, hold_time: float = 0.15) -> None:
        self._hold_time = hold_time
        self._fist_since: float | None = None
        self._fist_triggered = False

    def reset(self) -> None:
        self._fist_since = None
        self._fist_triggered = False

    def update(self, fist: bool) -> bool:
        """Return True once when a fist is held steady for hold_time."""
        now = time.time()
        triggered = False

        if fist:
            if self._fist_since is None:
                self._fist_since = now
            elif not self._fist_triggered and now - self._fist_since >= self._hold_time:
                triggered = True
                self._fist_triggered = True
        else:
            self._fist_since = None
            self._fist_triggered = False

        return triggered


class PinchScrollTracker:
    """Scroll while pinching and holding, then moving vertically."""

    def __init__(
        self,
        *,
        hold_time: float = 0.08,
        dead_zone: float = 1.5,
        pixels_per_tick: float = 1.2,
    ) -> None:
        self._hold_time = hold_time
        self._dead_zone = dead_zone
        self._pixels_per_tick = pixels_per_tick
        self._was_pinching = False
        self._start_time = 0.0
        self._start_y = 0.0
        self._last_y = 0.0
        self._accum = 0.0
        self._armed = False
        self._scrolling = False
        self._did_scroll = False

    def reset(self) -> None:
        self._was_pinching = False
        self._armed = False
        self._scrolling = False
        self._did_scroll = False
        self._accum = 0.0

    @property
    def scrolling(self) -> bool:
        return self._scrolling

    @property
    def did_scroll(self) -> bool:
        return self._did_scroll

    def update(self, pinching: bool, anchor_y: float, now: float) -> int:
        """Return scroll ticks for this frame (positive=up, negative=down)."""
        scroll_ticks = 0

        if pinching and not self._was_pinching:
            self._start_time = now
            self._start_y = anchor_y
            self._last_y = anchor_y
            self._accum = 0.0
            self._armed = False
            self._scrolling = False
            self._did_scroll = False

        if pinching:
            if not self._armed and now - self._start_time >= self._hold_time:
                self._armed = True

            if self._armed and abs(anchor_y - self._start_y) >= self._dead_zone:
                self._scrolling = True

            if self._scrolling:
                self._accum += anchor_y - self._last_y
                self._last_y = anchor_y
                ticks = round(self._accum / self._pixels_per_tick)
                if ticks != 0:
                    scroll_ticks = int(ticks)
                    self._accum -= ticks * self._pixels_per_tick
                    self._did_scroll = True

        if not pinching and self._was_pinching:
            self._armed = False
            self._scrolling = False
            self._accum = 0.0

        self._was_pinching = pinching
        return scroll_ticks

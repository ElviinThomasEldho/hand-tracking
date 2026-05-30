"""Signal smoothing for stable cursor movement."""

from __future__ import annotations

import math
import time


class OneEuroFilter:
    """Adaptive low-pass filter that reduces jitter but stays responsive in motion."""

    def __init__(
        self,
        *,
        min_cutoff: float = 1.1,
        beta: float = 0.08,
        d_cutoff: float = 1.0,
    ) -> None:
        self._min_cutoff = min_cutoff
        self._beta = beta
        self._d_cutoff = d_cutoff
        self._x_prev: float | None = None
        self._dx_prev = 0.0
        self._t_prev: float | None = None

    def reset(self, value: float) -> None:
        """Clear filter state and anchor at a new value."""
        now = time.time()
        self._x_prev = value
        self._dx_prev = 0.0
        self._t_prev = now

    def filter(self, value: float) -> float:
        """Return a smoothed value for the latest sample."""
        now = time.time()
        if self._x_prev is None or self._t_prev is None:
            self.reset(value)
            return value

        delta_t = now - self._t_prev
        if delta_t <= 0:
            return self._x_prev

        derivative_alpha = self._alpha(delta_t, self._d_cutoff)
        dx = (value - self._x_prev) / delta_t
        dx_hat = derivative_alpha * dx + (1.0 - derivative_alpha) * self._dx_prev

        cutoff = self._min_cutoff + self._beta * abs(dx_hat)
        value_alpha = self._alpha(delta_t, cutoff)
        x_hat = value_alpha * value + (1.0 - value_alpha) * self._x_prev

        self._x_prev = x_hat
        self._dx_prev = dx_hat
        self._t_prev = now
        return x_hat

    @staticmethod
    def _alpha(delta_t: float, cutoff: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / delta_t)


class CursorSmoother:
    """Smooth 2D cursor coordinates with dead zone, EMA, and velocity limiting."""

    def __init__(
        self,
        *,
        min_cutoff: float = 1.1,
        beta: float = 0.08,
        dead_zone: float = 3.0,
        ema_alpha: float = 0.65,
        max_step: float = 80.0,
    ) -> None:
        self._min_cutoff = min_cutoff
        self._beta = beta
        self._dead_zone = dead_zone
        self._ema_alpha = ema_alpha
        self._max_step = max_step
        self._x_filter = OneEuroFilter(min_cutoff=min_cutoff, beta=beta)
        self._y_filter = OneEuroFilter(min_cutoff=min_cutoff, beta=beta)
        self._output: tuple[float, float] | None = None
        self._ema: tuple[float, float] | None = None

    def reset(self) -> None:
        self._output = None
        self._ema = None
        self._x_filter = OneEuroFilter(min_cutoff=self._min_cutoff, beta=self._beta)
        self._y_filter = OneEuroFilter(min_cutoff=self._min_cutoff, beta=self._beta)

    def sync(self, x: float, y: float) -> None:
        """Anchor smoothing state at a screen position (e.g. after cursor unfreeze)."""
        self._x_filter.reset(x)
        self._y_filter.reset(y)
        self._output = (x, y)
        self._ema = (x, y)

    def apply_settings(
        self,
        *,
        min_cutoff: float | None = None,
        beta: float | None = None,
        dead_zone: float | None = None,
        ema_alpha: float | None = None,
        max_step: float | None = None,
    ) -> None:
        """Update smoothing parameters without clearing cursor state."""
        if min_cutoff is not None:
            self._min_cutoff = min_cutoff
            self._x_filter._min_cutoff = min_cutoff
            self._y_filter._min_cutoff = min_cutoff
        if beta is not None:
            self._beta = beta
            self._x_filter._beta = beta
            self._y_filter._beta = beta
        if dead_zone is not None:
            self._dead_zone = dead_zone
        if ema_alpha is not None:
            self._ema_alpha = ema_alpha
        if max_step is not None:
            self._max_step = max_step

    def smooth(self, x: float, y: float) -> tuple[int, int]:
        """Return stabilized screen coordinates."""
        filtered_x = self._x_filter.filter(x)
        filtered_y = self._y_filter.filter(y)

        if self._output is None:
            self._output = (filtered_x, filtered_y)
            self._ema = (filtered_x, filtered_y)
            return int(filtered_x), int(filtered_y)

        last_x, last_y = self._output
        if math.hypot(filtered_x - last_x, filtered_y - last_y) < self._dead_zone:
            assert self._ema is not None
            return int(self._ema[0]), int(self._ema[1])

        step_x = filtered_x - last_x
        step_y = filtered_y - last_y
        step_distance = math.hypot(step_x, step_y)
        if step_distance > self._max_step:
            scale = self._max_step / step_distance
            filtered_x = last_x + step_x * scale
            filtered_y = last_y + step_y * scale

        self._output = (filtered_x, filtered_y)

        assert self._ema is not None
        ema_x = self._ema_alpha * filtered_x + (1.0 - self._ema_alpha) * self._ema[0]
        ema_y = self._ema_alpha * filtered_y + (1.0 - self._ema_alpha) * self._ema[1]
        self._ema = (ema_x, ema_y)
        return int(ema_x), int(ema_y)

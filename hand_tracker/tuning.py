"""Live-tunable detection and cursor smoothing parameters."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TuningParams:
    """Runtime parameters adjustable from the camera window."""

    det: float = 0.5
    track: float = 0.5
    smooth_min_cutoff: float = 1.1
    smooth_beta: float = 0.08
    dead_zone: float = 3.0
    ema_alpha: float = 0.65
    max_step: float = 80.0
    active_margin: float = 0.06
    last_changed: str = ""

    def lines(self) -> list[tuple[str, str, str]]:
        """Return (label, value, key_hint) rows for the on-screen panel."""
        active_pct = int(max(0.0, (1.0 - 2 * self.active_margin) * 100))
        return [
            ("Active margin", f"{self.active_margin:.0%} ({active_pct}% area)", "A/a"),
            ("Detection", f"{self.det:.2f}", "D/d"),
            ("Tracking", f"{self.track:.2f}", "T/t"),
            ("Smooth cutoff", f"{self.smooth_min_cutoff:.2f}", "C/c"),
            ("Smooth beta", f"{self.smooth_beta:.2f}", "B/b"),
            ("Dead zone", f"{self.dead_zone:.1f}px", "Z/z"),
            ("EMA alpha", f"{self.ema_alpha:.2f}", "E/e"),
            ("Max step", f"{self.max_step:.0f}px", "M/m"),
        ]

    def handle_key(self, key: int) -> bool:
        """Adjust a parameter from a key press. Returns True if handled."""
        if key == ord("d"):
            self._set("det", max(0.1, self.det - 0.05))
            return True
        if key == ord("D"):
            self._set("det", min(0.95, self.det + 0.05))
            return True
        if key == ord("t"):
            self._set("track", max(0.1, self.track - 0.05))
            return True
        if key == ord("T"):
            self._set("track", min(0.95, self.track + 0.05))
            return True
        if key == ord("c"):
            self._set("smooth_min_cutoff", max(0.2, self.smooth_min_cutoff - 0.1))
            return True
        if key == ord("C"):
            self._set("smooth_min_cutoff", min(3.0, self.smooth_min_cutoff + 0.1))
            return True
        if key == ord("b"):
            self._set("smooth_beta", max(0.0, round(self.smooth_beta - 0.01, 2)))
            return True
        if key == ord("B"):
            self._set("smooth_beta", min(0.2, round(self.smooth_beta + 0.01, 2)))
            return True
        if key == ord("z"):
            self._set("dead_zone", max(0.0, self.dead_zone - 1.0))
            return True
        if key == ord("Z"):
            self._set("dead_zone", min(20.0, self.dead_zone + 1.0))
            return True
        if key == ord("e"):
            self._set("ema_alpha", max(0.1, round(self.ema_alpha - 0.05, 2)))
            return True
        if key == ord("E"):
            self._set("ema_alpha", min(1.0, round(self.ema_alpha + 0.05, 2)))
            return True
        if key == ord("m"):
            self._set("max_step", max(10.0, self.max_step - 5.0))
            return True
        if key == ord("M"):
            self._set("max_step", min(200.0, self.max_step + 5.0))
            return True
        if key == ord("a"):
            self._set("active_margin", max(0.0, round(self.active_margin - 0.02, 2)))
            return True
        if key == ord("A"):
            self._set("active_margin", min(0.4, round(self.active_margin + 0.02, 2)))
            return True
        return False

    def _set(self, name: str, value: float) -> None:
        setattr(self, name, value)
        self.last_changed = name

    @classmethod
    def from_cli(cls, det: float, track: float) -> TuningParams:
        return cls(det=det, track=track)

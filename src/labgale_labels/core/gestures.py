"""Stable gesture geometry independent from Flet and zoom.

Flet exposes pointer positions in logical pixels. Never sum `global_delta`
across updates: it already represents displacement since drag start in 1.1.
"""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class PointerOrigin:
    x: float | None
    y: float | None

    @classmethod
    def from_event(cls, event):
        point = getattr(event, "global_position", None)
        if point is None:
            return cls(None, None)
        return cls(float(point.x), float(point.y))

    def millimetres(self, update_event, px_per_mm: float) -> tuple[float, float]:
        if not isfinite(px_per_mm) or px_per_mm <= 0:
            raise ValueError("Scala di visualizzazione non valida")
        point = getattr(update_event, "global_position", None)
        if point is not None and self.x is not None and self.y is not None:
            dx = float(point.x) - self.x
            dy = float(point.y) - self.y
        else:
            # Flet 1.1: global_delta/local_delta are measured from drag start,
            # not between successive events. They are never accumulated.
            delta = getattr(update_event, "global_delta", None)
            if delta is None:
                delta = getattr(update_event, "local_delta", None)
            if delta is None:
                return (0.0, 0.0)
            dx, dy = float(delta.x), float(delta.y)
        if not (isfinite(dx) and isfinite(dy)):
            raise ValueError("Spostamento del puntatore non valido")
        return dx / px_per_mm, dy / px_per_mm

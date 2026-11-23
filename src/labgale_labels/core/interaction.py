"""Canvas hit testing and gesture states, independent of Flet rendering trees."""

from dataclasses import dataclass
from enum import StrEnum
from math import hypot


class InteractionState(StrEnum):
    IDLE = "idle"
    SELECTING = "selecting"
    DRAGGING = "dragging"
    RESIZING = "resizing"
    PANNING = "panning"
    EDITING_TEXT = "editing_text"


@dataclass
class CanvasInteraction:
    state: InteractionState = InteractionState.IDLE
    element_id: str | None = None
    axis: str | None = None
    pointer_origin: object | None = None
    x: float = 0
    y: float = 0
    width: float = 0
    height: float = 0

    def reset(self):
        self.state = InteractionState.IDLE
        self.element_id = self.axis = self.pointer_origin = None


def hit_test(document, x_px, y_px, scale, *, tolerance_px=5):
    """Topmost visible object wins, including locked objects and empty shape interiors.

    Thin horizontal separators get a screen-space tolerance without changing their
    physical geometry. Hidden objects never participate. Outside-page clicks miss.
    """
    if scale <= 0:
        raise ValueError("Scala non valida")
    if not (
        0 <= x_px <= document.dimensions.width_mm * scale
        and 0 <= y_px <= document.dimensions.height_mm * scale
    ):
        return None
    for element in reversed(document.elements):
        if not element.visible:
            continue
        x, y = element.position.x_mm * scale, element.position.y_mm * scale
        w, h = element.size.width_mm * scale, element.size.height_mm * scale
        if element.type == "line":
            cy = y + h / 2
            if x - tolerance_px <= x_px <= x + w + tolerance_px and abs(y_px - cy) <= max(
                h / 2, tolerance_px
            ):
                return element.id
        elif x <= x_px <= x + w and y <= y_px <= y + h:
            return element.id
    return None


def handle_hit(handles, x, y, size=22):
    """Nearest grip wins when large mouse hit targets overlap on small labels."""
    hits = []
    for axis, (left, top) in handles.items():
        if left <= x <= left + size and top <= y <= top + size:
            hits.append((hypot(x - left - size / 2, y - top - size / 2), axis))
    return min(hits)[1] if hits else None

"""Model-first editing session: millimetres, undo/redo and bounded geometry.

The Flet view owns the widgets; this module never imports Flet or MongoDB.
"""

from __future__ import annotations

from math import floor, isfinite
from uuid import uuid4

from .document import LabelDocument
from .elements import (
    GraphicElement,
    LabelElement,
    Position,
    ShapeElement,
    Size,
    TextElement,
    TextStyle,
)


class EditorSession:
    MIN_SIZE_MM = 2.0

    def __init__(self, document: LabelDocument, *, grid_mm: float = 0.5, history_limit: int = 100):
        self.document = document.model_copy(deep=True)
        self.selected_id: str | None = None
        self.grid_mm = grid_mm
        self.snap_to_grid = True
        self._history_limit = history_limit
        self._undo: list[str] = []
        self._redo: list[str] = []
        self._gesture_before: str | None = None
        self.selected_ids: set[str] = set()
        self._clipboard: list[LabelElement] = []
        self._gesture_origins = {}
        self.magnetic = False
        self.guides = []

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def selected(self) -> LabelElement | None:
        return next((item for item in self.document.elements if item.id == self.selected_id), None)

    def find(self, element_id: str) -> LabelElement:
        element = next((item for item in self.document.elements if item.id == element_id), None)
        if element is None:
            raise ValueError(f"Elemento non trovato: {element_id}")
        return element

    def select(self, element_id: str | None) -> None:
        if element_id is not None:
            self.find(element_id)
        self.selected_id = element_id
        self.selected_ids = {element_id} if element_id else set()

    def select_many(self, ids):
        ids = list(ids)
        for eid in ids:
            self.find(eid)
        self.selected_ids = set(ids)
        self.selected_id = ids[-1] if ids else None

    def prune_selection(self) -> None:
        """Keep primary and multi-selection valid after every document mutation."""
        valid = {element.id for element in self.document.elements}
        self.selected_ids.intersection_update(valid)
        if self.selected_id not in valid:
            self.selected_id = next(
                (
                    element.id
                    for element in reversed(self.document.elements)
                    if element.id in self.selected_ids
                ),
                None,
            )
        if self.selected_id is not None:
            self.selected_ids.add(self.selected_id)

    @staticmethod
    def minimum_size(element):
        return (0.5, 0.1) if element.type == "line" else (2.0, 1.0)

    def _snapshot(self) -> str:
        return self.document.to_json()

    def _commit(self, before: str) -> bool:
        self.prune_selection()
        if before == self._snapshot():
            return False
        self._undo.append(before)
        del self._undo[: -self._history_limit]
        self._redo.clear()
        return True

    def begin_gesture(self, element_id: str) -> None:
        if self._gesture_before is not None:
            raise RuntimeError("Un gesto è già in corso")
        if self.find(element_id).locked:
            raise ValueError("Elemento bloccato")
        element = self.find(element_id)
        if element.group_id:
            self.select_many(
                [e.id for e in self.document.elements if e.group_id == element.group_id]
            )
        elif element_id not in self.selected_ids:
            self.select(element_id)
        self.selected_id = element_id
        self._gesture_before = self._snapshot()
        self._gesture_origins = {
            e.id: e.model_copy(deep=True)
            for e in self.document.elements
            if e.id in self.selected_ids and not e.locked
        }
        self.guides = []

    def end_gesture(self) -> bool:
        if self._gesture_before is None:
            return False
        before = self._gesture_before
        self._gesture_before = None
        self.guides = []
        return self._commit(before)

    def cancel_gesture(self) -> None:
        if self._gesture_before is not None:
            self.document = LabelDocument.from_json(self._gesture_before)
            self._gesture_before = None
            self.guides = []

    def _edit(self, change) -> bool:
        if self._gesture_before is not None:
            raise RuntimeError("Terminare il trascinamento prima di modificare le proprietà")
        before = self._snapshot()
        try:
            change()
        except Exception:
            self.document = LabelDocument.from_json(before)
            self.prune_selection()
            raise
        return self._commit(before)

    def _snap(self, value: float) -> float:
        if not isfinite(value):
            raise ValueError("Le coordinate devono essere finite")
        if self.snap_to_grid and self.grid_mm > 0:
            value = floor(value / self.grid_mm + 0.5) * self.grid_mm
        return round(value, 3)

    @staticmethod
    def _bounded(value: float, maximum: float) -> float:
        return max(0.0, min(value, maximum))

    def _set_position(self, element: LabelElement, x: float, y: float) -> None:
        element.position = Position(
            x_mm=self._bounded(
                self._snap(x), self.document.dimensions.width_mm - element.size.width_mm
            ),
            y_mm=self._bounded(
                self._snap(y), self.document.dimensions.height_mm - element.size.height_mm
            ),
        )

    def move_to(self, element_id: str, x_mm: float, y_mm: float) -> bool:
        element = self.find(element_id)
        if element.locked:
            return False
        if self._gesture_before is not None:
            origin = self._gesture_origins[element_id]
            dx = self._snap(x_mm - origin.position.x_mm)
            dy = self._snap(y_mm - origin.position.y_mm)
            origins = list(self._gesture_origins.values())
            dx = max(
                -min(e.position.x_mm for e in origins),
                min(
                    dx,
                    self.document.dimensions.width_mm
                    - max(e.position.x_mm + e.size.width_mm for e in origins),
                ),
            )
            dy = max(
                -min(e.position.y_mm for e in origins),
                min(
                    dy,
                    self.document.dimensions.height_mm
                    - max(e.position.y_mm + e.size.height_mm for e in origins),
                ),
            )
            if self.magnetic and len(origins) == 1:
                dx, dy = self._magnet(origin, dx, dy)
            for eid, start in self._gesture_origins.items():
                self.find(eid).position = Position(
                    x_mm=start.position.x_mm + dx, y_mm=start.position.y_mm + dy
                )
            return True
        return self._edit(lambda: self._set_position(element, x_mm, y_mm))

    def _magnet(self, origin, dx, dy):
        self.guides = []
        for axis, span, delta in (("x", "width", dx), ("y", "height", dy)):
            position = getattr(origin.position, axis + "_mm") + delta
            size = getattr(origin.size, span + "_mm")
            dimension = getattr(self.document.dimensions, span + "_mm")
            targets = [0, dimension / 2, dimension]
            for other in self.document.elements:
                if other.id not in self._gesture_origins and other.visible:
                    p = getattr(other.position, axis + "_mm")
                    length = getattr(other.size, span + "_mm")
                    targets.extend((p, p + length / 2, p + length))
            candidates = [
                (abs(t - (position + offset)), t - (position + offset), t)
                for t in targets
                for offset in (0, size / 2, size)
                if 0 <= position + t - (position + offset) <= dimension - size
            ]
            if candidates:
                distance, correction, target = min(candidates)
                if distance <= 0.4:
                    delta += correction
                    self.guides.append((axis, target))
            if axis == "x":
                dx = delta
            else:
                dy = delta
        return dx, dy

    def _set_size(self, element: LabelElement, width: float, height: float) -> None:
        max_w = self.document.dimensions.width_mm - element.position.x_mm
        max_h = self.document.dimensions.height_mm - element.position.y_mm
        min_w, min_h = self.minimum_size(element)
        if max_w < min_w or max_h < min_h:
            raise ValueError("Spazio insufficiente per ridimensionare")
        element.size = Size(
            width_mm=min(max_w, max(min_w, self._snap(width))),
            height_mm=min(max_h, max(min_h, self._snap(height))),
        )

    def resize_to(self, element_id: str, width_mm: float, height_mm: float) -> bool:
        element = self.find(element_id)
        if element.locked:
            return False
        if self._gesture_before is not None:
            origin = self._gesture_origins[element_id]
            width = origin.size.width_mm + self._snap(width_mm - origin.size.width_mm)
            height = origin.size.height_mm + self._snap(height_mm - origin.size.height_mm)
            min_w, min_h = self.minimum_size(element)
            element.size = Size(
                width_mm=min(
                    self.document.dimensions.width_mm - element.position.x_mm, max(min_w, width)
                ),
                height_mm=min(
                    self.document.dimensions.height_mm - element.position.y_mm, max(min_h, height)
                ),
            )
            return True
        return self._edit(lambda: self._set_size(element, width_mm, height_mm))

    def set_geometry(
        self, element_id: str, *, x: float, y: float, width: float, height: float
    ) -> bool:
        element = self.find(element_id)
        if element.locked:
            return False

        def modify():
            max_w = self.document.dimensions.width_mm
            max_h = self.document.dimensions.height_mm
            min_w, min_h = self.minimum_size(element)
            w = min(max_w, max(min_w, width))
            h = min(max_h, max(min_h, height))
            if not all(isfinite(v) for v in (x, y, width, height)):
                raise ValueError("Le coordinate devono essere finite")
            element.size = Size(width_mm=w, height_mm=h)
            element.position = Position(
                x_mm=self._bounded(x, max_w - w), y_mm=self._bounded(y, max_h - h)
            )

        return self._edit(modify)

    def add(
        self,
        kind: str,
        *,
        x_mm: float | None = None,
        y_mm: float | None = None,
        field: str | None = None,
    ) -> LabelElement:
        if len(self.document.elements) >= 500:
            raise ValueError("Numero massimo di elementi: 500")
        width = self.document.dimensions.width_mm
        height = self.document.dimensions.height_mm
        w = min(42.0, width)
        h = min(8.0 if kind in ("text", "field") else (2.0 if kind == "line" else 16.0), height)
        if w < self.MIN_SIZE_MM or h < self.MIN_SIZE_MM:
            raise ValueError("Dimensioni dell'etichetta troppo piccole")
        x = (width - w) / 2 if x_mm is None else x_mm
        y = (height - h) / 2 if y_mm is None else y_mm
        x = self._bounded(self._snap(x), width - w)
        y = self._bounded(self._snap(y), height - h)
        eid = uuid4().hex
        base = {
            "id": eid,
            "position": Position(x_mm=x, y_mm=y),
            "size": Size(width_mm=w, height_mm=h),
        }
        if kind == "text":
            element: LabelElement = TextElement(
                **base, text="Nuovo testo", style=TextStyle(font_size_pt=9)
            )
        elif kind == "field":
            element = TextElement(
                **base, field=field or "nome_preparazione", style=TextStyle(font_size_pt=8)
            )
        elif kind in ("image", "qr", "barcode"):
            if kind == "qr":
                base["size"] = Size(width_mm=min(16, width), height_mm=min(16, height))
            element = GraphicElement(
                **base, type=kind, value="{{numero_lotto}}" if kind != "image" else ""
            )
        elif kind in ("rectangle", "line"):
            element = ShapeElement(**base, type=kind)
        else:
            raise ValueError(f"Tipo non implementato: {kind}")
        self._edit(lambda: self.document.elements.append(element))
        self.select(eid)
        return element

    def delete(self, element_id: str) -> bool:
        element = self.find(element_id)
        if element.locked:
            return False
        did_change = self._edit(lambda: self.document.elements.remove(element))
        return did_change

    def duplicate(self, element_id: str) -> LabelElement:
        if len(self.document.elements) >= 500:
            raise ValueError("Numero massimo di elementi: 500")
        original = self.find(element_id)
        element = original.model_copy(deep=True)
        element.id = uuid4().hex
        element.locked = False
        self._set_position(element, original.position.x_mm + 2, original.position.y_mm + 2)
        self._edit(lambda: self.document.elements.append(element))
        self.select(element.id)
        return element

    def set_text(self, element_id: str, *, text: str | None, field: str | None) -> bool:
        element = self.find(element_id)
        if not isinstance(element, TextElement) or element.locked:
            return False

        def modify():
            element.text = text if field is None else None
            element.field = field

        return self._edit(modify)

    def set_style(
        self,
        element_id: str,
        *,
        font_size_pt: float | None = None,
        bold: bool | None = None,
        italic: bool | None = None,
        alignment: str | None = None,
        font_family: str | None = None,
        color: str | None = None,
    ) -> bool:
        element = self.find(element_id)
        if not isinstance(element, TextElement) or element.locked:
            return False

        def modify():
            style = element.style.model_dump()
            if font_size_pt is not None:
                style["font_size_pt"] = font_size_pt
            if bold is not None:
                style["bold"] = bold
            if italic is not None:
                style["italic"] = italic
            if alignment is not None:
                style["alignment"] = alignment
            if font_family is not None:
                style["font_family"] = font_family
            if color is not None:
                style["color"] = color
            element.style = TextStyle.model_validate(style)

        return self._edit(modify)

    def selection_elements(self):
        ids = self.selected_ids or ({self.selected_id} if self.selected_id else set())
        return [e for e in self.document.elements if e.id in ids]

    def set_selection_style(self, **changes):
        """Apply a text property to all editable selected texts in one undo step."""
        if changes.keys() - TextStyle.model_fields.keys():
            raise ValueError("Proprietà del testo non valida")
        changes = {key: value for key, value in changes.items() if value is not None}
        targets = [
            e for e in self.selection_elements() if isinstance(e, TextElement) and not e.locked
        ]
        candidates = [
            (e, TextStyle.model_validate({**e.style.model_dump(), **changes})) for e in targets
        ]

        def change():
            for element, style in candidates:
                element.style = style

        return self._edit(change)

    def can_merge_text_selection(self):
        items = self.selection_elements()
        return len(items) >= 2 and all(
            isinstance(e, TextElement) and not e.locked and e.visible for e in items
        )

    def merge_text_selection(self):
        """Join texts in reading order; preserve dynamic bindings as named tokens."""
        if not self.can_merge_text_selection():
            raise ValueError("Seleziona almeno due campi di testo visibili e sbloccati")
        from .text_layout import text_lines
        from .units import pt_to_mm

        items = sorted(self.selection_elements(), key=lambda e: (e.position.y_mm, e.position.x_mm))
        ids = {e.id for e in items}
        left = min(e.position.x_mm for e in items)
        top = min(e.position.y_mm for e in items)
        right = max(e.position.x_mm + e.size.width_mm for e in items)
        bottom = max(e.position.y_mm + e.size.height_mm for e in items)
        if left < 0 or top < 0 or right > self.document.dimensions.width_mm + 0.001:
            raise ValueError("Riporta i campi entro la larghezza dell'etichetta prima di unirli")
        prefix = (
            "legacy-body-"
            if all(e.id.startswith("legacy-body-") for e in items)
            else "legacy-footer-"
            if all(e.id.startswith("legacy-footer-") for e in items)
            else "merged-"
        )
        merged = items[0].model_copy(deep=True)
        merged.id = prefix + uuid4().hex
        merged.name = "Testi uniti"
        merged.group_id = None
        merged.field = None
        merged.text = "\n".join("{{" + e.field + "}}" if e.field else (e.text or "") for e in items)
        merged.position = Position(x_mm=left, y_mm=top)
        merged.size = Size(width_mm=right - left, height_mm=max(0.1, bottom - top))
        lines = len(text_lines(merged.text, merged))
        needed = merged.style.font_size_pt * (1.25 + 1.2 * (lines - 1))
        available = self.document.dimensions.height_mm - top
        if available <= 0:
            raise ValueError("Riporta i campi nell'etichetta prima di unirli")
        merged.size.height_mm = min(available, max(bottom - top, pt_to_mm(needed)))
        # Keep the text intact even if it exceeds the page: normal overflow checks
        # remain visible and the user can resize or edit the resulting field.
        insertion = min(i for i, e in enumerate(self.document.elements) if e.id in ids)

        def change():
            remaining = [e for e in self.document.elements if e.id not in ids]
            remaining.insert(insertion, merged)
            self.document.elements = remaining
            self.select(merged.id)

        return self._edit(change)

    def set_shape(
        self,
        element_id: str,
        *,
        stroke_color: str | None = None,
        fill_color: str | None = None,
        stroke_width_pt: float | None = None,
    ) -> bool:
        element = self.find(element_id)
        if not isinstance(element, ShapeElement) or element.locked:
            return False

        def modify():
            state = element.model_dump()
            if stroke_color is not None:
                state["stroke_color"] = stroke_color
            if fill_color is not None:
                state["fill_color"] = fill_color or None
            if stroke_width_pt is not None:
                state["stroke_width_pt"] = stroke_width_pt
            updated = ShapeElement.model_validate(state)
            element.stroke_color = updated.stroke_color
            element.fill_color = updated.fill_color
            element.stroke_width_pt = updated.stroke_width_pt

        return self._edit(modify)

    def toggle(self, element_id: str, property_name: str) -> bool:
        if property_name not in ("visible", "locked"):
            raise ValueError("Proprietà non gestita")
        element = self.find(element_id)
        return self._edit(
            lambda: setattr(element, property_name, not getattr(element, property_name))
        )

    def change_layer(self, element_id: str, direction: int) -> bool:
        if self.find(element_id).locked:
            return False
        items = self.document.elements
        i = next((i for i, item in enumerate(items) if item.id == element_id), None)
        if i is None:
            raise ValueError("Elemento non trovato")
        j = max(0, min(len(items) - 1, i + (1 if direction > 0 else -1)))
        if i == j:
            return False
        return self._edit(lambda: items.insert(j, items.pop(i)))

    def rename_element(self, eid, name):
        element = self.find(eid)
        if element.locked:
            return False
        return self._edit(lambda: setattr(element, "name", name.strip()))

    def copy_selection(self):
        ids = self.selected_ids or ({self.selected_id} if self.selected_id else set())
        self._clipboard = [e.model_copy(deep=True) for e in self.document.elements if e.id in ids]

    def paste(self):
        if len(self.document.elements) + len(self._clipboard) > 500:
            raise ValueError("Numero massimo di elementi: 500")
        clones = [e.model_copy(deep=True) for e in self._clipboard]
        groups = {}
        for element in clones:
            element.id = uuid4().hex
            element.locked = False
            if element.group_id:
                element.group_id = groups.setdefault(element.group_id, uuid4().hex)
            self._set_position(element, element.position.x_mm + 2, element.position.y_mm + 2)
        self._edit(lambda: self.document.elements.extend(clones))
        self.select_many([e.id for e in clones])

    def group_selection(self, ungroup=False):
        ids = self.selected_ids
        if len(ids) < 2 and not ungroup:
            raise ValueError("Seleziona almeno due elementi nei livelli")
        group = None if ungroup else uuid4().hex

        def change():
            for element in self.document.elements:
                if element.id in ids and not element.locked:
                    element.group_id = group

        return self._edit(change)

    def align_selection(self, mode):
        items = [e for e in self.document.elements if e.id in self.selected_ids and not e.locked]
        if len(items) < 2:
            raise ValueError("Seleziona almeno due elementi")
        left = min(e.position.x_mm for e in items)
        right = max(e.position.x_mm + e.size.width_mm for e in items)
        top = min(e.position.y_mm for e in items)
        bottom = max(e.position.y_mm + e.size.height_mm for e in items)

        def change():
            for e in items:
                if mode == "left":
                    e.position.x_mm = left
                elif mode == "right":
                    e.position.x_mm = right - e.size.width_mm
                elif mode == "center":
                    e.position.x_mm = (left + right - e.size.width_mm) / 2
                elif mode == "top":
                    e.position.y_mm = top
                elif mode == "bottom":
                    e.position.y_mm = bottom - e.size.height_mm
                else:
                    raise ValueError("Allineamento non valido")

        return self._edit(change)

    def distribute_selection(self, axis):
        if axis not in ("x", "y"):
            raise ValueError("Asse non valido")
        items = [e for e in self.document.elements if e.id in self.selected_ids and not e.locked]
        if len(items) < 3:
            raise ValueError("Seleziona almeno tre elementi")
        horizontal = axis == "x"
        pos = lambda e: e.position.x_mm if horizontal else e.position.y_mm
        size = lambda e: e.size.width_mm if horizontal else e.size.height_mm
        items.sort(key=pos)
        span = pos(items[-1]) + size(items[-1]) - pos(items[0])
        gap = (span - sum(size(e) for e in items)) / (len(items) - 1)
        if gap < 0:
            raise ValueError("Spazio insufficiente per distribuire senza sovrapposizioni")

        def change():
            cursor = pos(items[0])
            for e in items:
                setattr(e.position, "x_mm" if horizontal else "y_mm", cursor)
                cursor += size(e) + gap

        return self._edit(change)

    def resize_document(self, width_mm: float, height_mm: float) -> bool:
        if not (2 <= width_mm <= 500 and 2 <= height_mm <= 500):
            raise ValueError("Dimensioni consentite: da 2 a 500 mm")

        def change():
            self.document.dimensions.width_mm = width_mm
            self.document.dimensions.height_mm = height_mm
            self.document.dimensions.orientation = (
                "landscape" if width_mm >= height_mm else "portrait"
            )

        return self._edit(change)

    def replace_document(self, document: LabelDocument) -> None:
        self.document = document.model_copy(deep=True)
        self.selected_id = None
        self.selected_ids.clear()
        self._gesture_before = None
        self._undo.clear()
        self._redo.clear()

    def undo(self) -> bool:
        if not self._undo or self._gesture_before is not None:
            return False
        self._redo.append(self._snapshot())
        self.document = LabelDocument.from_json(self._undo.pop())
        self.prune_selection()
        return True

    def redo(self) -> bool:
        if not self._redo or self._gesture_before is not None:
            return False
        self._undo.append(self._snapshot())
        self.document = LabelDocument.from_json(self._redo.pop())
        self.prune_selection()
        return True


def starter_document() -> LabelDocument:
    return LabelDocument.from_json_dict(
        {
            "schema_version": 1,
            "template_id": uuid4().hex,
            "name": "Etichetta 70 × 40 mm",
            "dimensions": {"width_mm": 70, "height_mm": 40},
            "elements": [
                {
                    "id": "title",
                    "type": "text",
                    "field": "nome_preparazione",
                    "position": {"x_mm": 3, "y_mm": 3},
                    "size": {"width_mm": 64, "height_mm": 8},
                    "style": {"font_size_pt": 10, "bold": True, "alignment": "center"},
                },
                {
                    "id": "rule",
                    "type": "line",
                    "position": {"x_mm": 3, "y_mm": 12},
                    "size": {"width_mm": 64, "height_mm": 2},
                },
                {
                    "id": "usage",
                    "type": "text",
                    "field": "modalita_uso",
                    "position": {"x_mm": 3, "y_mm": 15},
                    "size": {"width_mm": 64, "height_mm": 7},
                    "style": {"font_size_pt": 8},
                },
                {
                    "id": "expiry",
                    "type": "text",
                    "field": "data_scadenza",
                    "position": {"x_mm": 3, "y_mm": 26},
                    "size": {"width_mm": 64, "height_mm": 6},
                    "style": {"font_size_pt": 8},
                },
            ],
        }
    )

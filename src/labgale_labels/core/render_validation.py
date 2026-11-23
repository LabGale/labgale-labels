"""Check actual PDF-bound text for clipping before generating an operational label."""

from __future__ import annotations

from collections.abc import Mapping

from reportlab.pdfbase.pdfmetrics import stringWidth

from .background import background_bytes
from .document import LabelDocument
from .elements import GraphicElement, TextElement
from .graphics import graphic_bytes
from .text_bindings import resolve_text
from .text_layout import font_name, text_lines
from .units import mm_to_pt
from .validation import ValidationIssue


def validate_rendered_text(
    document: LabelDocument, data: Mapping[str, object]
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if document.background and document.background.visible:
        try:
            background_bytes(
                document.background, document.dimensions.width_mm, document.dimensions.height_mm
            )
        except ValueError as exc:
            issues.append(ValidationIssue("INVALID_BACKGROUND", "error", str(exc)))
    for element in document.elements:
        if element.visible and isinstance(element, GraphicElement):
            try:
                graphic_bytes(element, data)
            except ValueError as exc:
                issues.append(ValidationIssue("INVALID_GRAPHIC", "error", str(exc), element.id))
        if not element.visible or not isinstance(element, TextElement):
            continue
        value = (
            str(data.get(element.field, ""))
            if element.field
            else resolve_text(element.text or "", data)
        )
        if not value:
            continue
        style = element.style
        lines = len(text_lines(value, element))
        required_height_pt = style.font_size_pt + (lines - 1) * 1.2 * style.font_size_pt
        available_pt = mm_to_pt(element.size.height_mm)
        if any(
            stringWidth(line, font_name(style), style.font_size_pt)
            > mm_to_pt(element.size.width_mm) + 0.01
            for line in text_lines(value, element)
        ):
            issues.append(
                ValidationIssue(
                    "TEXT_WIDTH_OVERFLOW",
                    "error",
                    f"'{element.id}': una parola supera la larghezza del riquadro.",
                    element.id,
                )
            )
        if required_height_pt > available_pt + 0.01:
            issues.append(
                ValidationIssue(
                    "TEXT_OVERFLOW",
                    "error",
                    f"'{element.id}': {lines} righe non entrano nel riquadro "
                    f"(richiesti {required_height_pt:.1f} pt, disponibili {available_pt:.1f} pt).",
                    element.id,
                )
            )
    return issues

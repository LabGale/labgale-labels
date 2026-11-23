"""Editable working documents built from the manager's resolved single-label plan."""

from ..core.document import LabelDocument
from ..core.elements import ShapeElement, TextElement
from ..core.render_validation import validate_rendered_text
from ..core.text_bindings import resolve_text
from ..core.text_layout import text_lines
from ..core.units import mm_to_pt
from ..core.validation import ValidationIssue, validate_document


def has_editable_layout(job):
    return bool(job and job.single_label and all(item.layout is not None for item in job.items))


def layout_document(item):
    elements = []
    for index, row in enumerate(item.layout.elements):
        eid = f"legacy-{row.role}-{index}"
        if row.role == "footer" and row.type == "line":
            eid = "legacy-footer-divider"
        element = {
            "id": eid,
            "type": row.type,
            "name": f"Riga {index + 1}",
            "position": {"x_mm": row.x_mm, "y_mm": row.y_mm},
            "size": {"width_mm": row.width_mm, "height_mm": row.height_mm},
            "locked": False,
        }
        if row.type == "text":
            element.update(
                text=row.text,
                style={
                    "font_size_pt": row.font_size_pt,
                    "bold": row.bold,
                    "italic": row.italic,
                    "alignment": row.alignment,
                },
            )
        else:
            element.update(
                name="Separatore", stroke_width_pt=row.stroke_width_pt, stroke_color="#000000"
            )
        elements.append(element)
    return LabelDocument.from_json_dict(
        {
            "schema_version": 1,
            "template_id": f"labgale-single-{item.category}",
            "name": "LabGale · etichetta unica modificabile",
            "category": item.category,
            "dimensions": {"width_mm": item.layout.width_mm, "height_mm": item.layout.height_mm},
            "elements": elements,
        }
    )


def materialize_document(document, values):
    """A working copy: editable text without modifying the reusable source template."""
    result = document.model_copy(deep=True)
    for element in result.elements:
        if isinstance(element, TextElement):
            element.text = (
                str(values.get(element.field, ""))
                if element.field
                else resolve_text(element.text or "", values)
            )
            element.field = None
            element.locked = False
    return result


def anonymous_template(document):
    """Reusable geometry contains no patient or working text, including later additions."""
    result = document.model_copy(deep=True)
    for element in result.elements:
        if isinstance(element, TextElement):
            element.text = "" if element.field else "Testo"
    return result


def validate_editable_layout(document, values):
    issues = validate_document(document) + validate_rendered_text(document, values)
    divider = next(
        (
            e
            for e in document.elements
            if e.id == "legacy-footer-divider" and e.visible and isinstance(e, ShapeElement)
        ),
        None,
    )
    for element in document.elements:
        if not element.visible or not isinstance(element, TextElement):
            continue
        value = (
            str(values.get(element.field, ""))
            if element.field
            else resolve_text(element.text or "", values)
        )
        try:
            value.encode("cp1252")
        except UnicodeEncodeError:
            issues.append(
                ValidationIssue(
                    "UNSUPPORTED_TEXT",
                    "error",
                    "Il testo contiene caratteri non supportati dai font PDF disponibili",
                    element.id,
                )
            )
        if divider and element.id.startswith("legacy-body-") and value:
            lines = len(text_lines(value, element))
            required = element.style.font_size_pt * (1.25 + 1.2 * (lines - 1))
            bottom = element.position.y_mm + required / mm_to_pt(1)
            boundary = divider.position.y_mm + divider.size.height_mm / 2
            if bottom > boundary + 0.01:
                issues.append(
                    ValidationIssue(
                        "FOOTER_OVERLAP",
                        "error",
                        "Una riga entra nel piè di pagina: accorciare il testo o riposizionarla.",
                        element.id,
                    )
                )
    return issues

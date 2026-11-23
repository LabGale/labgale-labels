from dataclasses import dataclass

from .document import LabelDocument
from .field_registry import FIELD_REGISTRY
from .text_bindings import TOKENS


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    severity: str
    message: str
    element_id: str | None = None


def validate_document(document: LabelDocument) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    seen: set[str] = set()
    width = document.dimensions.width_mm
    height = document.dimensions.height_mm

    for element in document.elements:
        if element.id in seen:
            issues.append(
                ValidationIssue(
                    "DUPLICATE_ID", "error", f"ID elemento duplicato: {element.id}", element.id
                )
            )
        seen.add(element.id)

        x, y = element.position.x_mm, element.position.y_mm
        w, h = element.size.width_mm, element.size.height_mm
        if x < 0 or y < 0 or x + w > width or y + h > height:
            issues.append(
                ValidationIssue(
                    "OUT_OF_BOUNDS",
                    "error",
                    "L'elemento supera i limiti dell'etichetta.",
                    element.id,
                )
            )

        margin = document.safety_margin_mm
        if (
            element.visible
            and margin
            and (x < margin or y < margin or x + w > width - margin or y + h > height - margin)
        ):
            issues.append(
                ValidationIssue(
                    "SAFETY_MARGIN",
                    "warning",
                    "Elemento oltre il margine di sicurezza.",
                    element.id,
                )
            )
        if element.type in {"qr", "barcode"}:
            for token in TOKENS.findall(element.value):
                if token not in FIELD_REGISTRY:
                    issues.append(
                        ValidationIssue(
                            "UNKNOWN_TOKEN",
                            "error",
                            f"Campo codice sconosciuto: {token}",
                            element.id,
                        )
                    )
        if getattr(element, "type", None) == "text":
            field = getattr(element, "field", None)
            if field and field not in FIELD_REGISTRY:
                issues.append(
                    ValidationIssue(
                        "UNKNOWN_FIELD",
                        "error",
                        f"Campo dinamico non registrato: {field}",
                        element.id,
                    )
                )
            for token in TOKENS.findall(element.text or ""):
                if token not in FIELD_REGISTRY:
                    issues.append(
                        ValidationIssue(
                            "UNKNOWN_TOKEN",
                            "error",
                            f"Campo nel testo non registrato: {token}",
                            element.id,
                        )
                    )
            style = getattr(element, "style", None)
            if style and style.font_size_pt < 5:
                issues.append(
                    ValidationIssue(
                        "SMALL_FONT",
                        "warning",
                        "Carattere inferiore a 5 pt: verificare la leggibilità.",
                        element.id,
                    )
                )
    return issues

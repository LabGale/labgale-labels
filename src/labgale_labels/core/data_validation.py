"""Versioned data checks, separate from pharmaceutical approval and rendering."""

from .elements import TextElement
from .text_bindings import TOKENS
from .validation import ValidationIssue

RULESET_VERSION = "NBP-9.2-review-1"
REQUIRED = {
    "magistrale": (
        "farmacia_nome",
        "farmacia_indirizzo",
        "farmacia_telefono",
        "medico",
        "numero_lotto",
        "data_preparazione",
        "data_scadenza",
        "contenuto",
        "composizione_etichetta",
        "modalita_uso",
    ),
    "officinale": (
        "farmacia_nome",
        "farmacia_indirizzo",
        "farmacia_telefono",
        "titolo_monografia",
        "numero_lotto",
        "data_preparazione",
        "data_scadenza",
        "contenuto",
        "composizione_etichetta",
        "modalita_uso",
    ),
}
OPTIONAL = {"paziente", "ricetta.paziente", "prezzo_visualizzato", "preparazione.prezzo"}


def validate_label_data(document, data):
    issues = []
    for key in REQUIRED.get(document.category, ()):
        if not str(data.get(key) or "").strip():
            issues.append(ValidationIssue("REQUIRED_DATA", "error", f"Dato da verificare: {key}"))
    for element in document.elements:
        if not element.visible or not isinstance(element, TextElement):
            continue
        keys = [element.field] if element.field else TOKENS.findall(element.text or "")
        for key in keys:
            if key not in OPTIONAL and not str(data.get(key) or "").strip():
                issues.append(
                    ValidationIssue(
                        "UNRESOLVED_DATA",
                        "error",
                        f"'{element.id}': dato mancante {key}",
                        element.id,
                    )
                )
    return issues

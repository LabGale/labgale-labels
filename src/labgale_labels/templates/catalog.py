"""Discover JSON templates without a filename registry, including package resources."""

from dataclasses import dataclass, field
from typing import Any

from ..core.document import LabelDocument

MAX_TEMPLATE_BYTES = 2_000_000


@dataclass
class TemplateCatalog:
    entries: list[tuple[Any, LabelDocument]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def read_template(resource) -> LabelDocument:
    with resource.open("rb") as stream:
        raw = stream.read(MAX_TEMPLATE_BYTES + 1)
    if len(raw) > MAX_TEMPLATE_BYTES:
        raise ValueError("File JSON troppo grande (massimo 2 MB)")
    try:
        return LabelDocument.from_json(raw.decode("utf-8-sig"))
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ValueError(f"JSON modello non valido: {exc}") from exc


def discover_templates(root) -> TemplateCatalog:
    catalog = TemplateCatalog()
    if not root.is_dir():
        return catalog
    try:
        resources = sorted(root.iterdir(), key=lambda item: item.name.casefold())
    except OSError as exc:
        catalog.errors.append(f"Impossibile leggere la cartella: {exc}")
        return catalog
    for resource in resources:
        if not resource.name.lower().endswith(".json") or not resource.is_file():
            continue
        try:
            catalog.entries.append((resource, read_template(resource)))
        except (ValueError, OSError) as exc:
            catalog.errors.append(f"{resource.name}: {str(exc)[:600]}")
    catalog.entries.sort(key=lambda entry: (entry[1].name.casefold(), entry[0].name.casefold()))
    return catalog

"""Atomic local template storage. Built-ins are never written here."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from .catalog import discover_templates
from .io import import_template


class TemplateLibrary:
    def __init__(self, root):
        self.root = Path(root)

    def scan(self):
        return discover_templates(self.root)

    def entries(self):
        return self.scan().entries

    def _owned(self, path):
        path = Path(path)
        if path.parent.resolve() != self.root.resolve() or path.suffix.lower() != ".json":
            raise ValueError("Il modello non appartiene alla libreria personale")
        return path

    def save(self, document, path=None):
        doc = document.model_copy(deep=True)
        now = datetime.now(UTC)
        if path is None:
            doc.template_id = uuid4().hex
            doc.created_at = now
            path = self.root / f"{doc.template_id}.json"
        else:
            path = self._owned(path)
            stored = import_template(path)
            doc.template_id = stored.template_id
            doc.created_at = stored.created_at
        doc.modified_at = now
        self.root.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        try:
            temp.write_text(doc.to_json(), encoding="utf-8")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
        return path, doc

    def rename(self, path, name):
        path = self._owned(path)
        if not name.strip():
            raise ValueError("Il nome non può essere vuoto")
        doc = import_template(path)
        doc.name = name.strip()
        return self.save(doc, path)

    def duplicate(self, path):
        doc = import_template(self._owned(path))
        doc.name += " · copia"
        return self.save(doc)

    def delete(self, path):
        self._owned(path).unlink()

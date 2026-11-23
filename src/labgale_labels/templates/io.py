from pathlib import Path

from ..core.document import LabelDocument
from .catalog import read_template


def export_template(document: LabelDocument, path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(document.to_json(), encoding="utf-8")
    return target


def import_template(path: str | Path) -> LabelDocument:
    return read_template(Path(path))

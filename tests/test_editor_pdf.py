from pathlib import Path

import pytest

from labgale_labels.core.editor import EditorSession, starter_document
from labgale_labels.printing.pdf_service import PdfService


def test_pdf_is_70_by_40_mm_and_contains_placeholders(tmp_path: Path):
    from pypdf import PdfReader

    editor = EditorSession(starter_document())
    editor.add("text", x_mm=2, y_mm=35)
    path = tmp_path / "render.pdf"
    PdfService().generate(
        editor.document,
        {
            "nome_preparazione": "[nome_preparazione]",
            "modalita_uso": "[modalita_uso]",
            "data_scadenza": "[data_scadenza]",
        },
        str(path),
    )
    assert path.exists()
    reader = PdfReader(path)
    page = reader.pages[0]
    assert float(page.mediabox.width) == pytest.approx(70 * 72 / 25.4, abs=0.01)
    assert float(page.mediabox.height) == pytest.approx(40 * 72 / 25.4, abs=0.01)
    assert "[nome_preparazione]" in page.extract_text()

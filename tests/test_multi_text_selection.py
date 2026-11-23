from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pypdf import PdfReader

from labgale_labels.core.document import LabelDocument
from labgale_labels.core.editor import EditorSession
from labgale_labels.core.elements import TextElement
from labgale_labels.core.render_validation import validate_rendered_text
from labgale_labels.core.text_bindings import resolve_text
from labgale_labels.printing.pdf_service import PdfService
from labgale_labels.ui.app import LabelsEditor


def document():
    def text(eid, value, x, y, size=7):
        return {
            "id": eid,
            "type": "text",
            "text": value,
            "position": {"x_mm": x, "y_mm": y},
            "size": {"width_mm": 30, "height_mm": 4},
            "style": {"font_size_pt": size},
        }

    return LabelDocument.from_json_dict(
        {
            "template_id": "multi",
            "name": "Test multiplo",
            "dimensions": {"width_mm": 70, "height_mm": 40},
            "elements": [
                text("third", "Terza", 3, 15, 9),
                text("first", "Prima", 1, 1),
                text("second", "Seconda\ncontinua", 2, 6, 8),
                {
                    "id": "shape",
                    "type": "rectangle",
                    "position": {"x_mm": 50, "y_mm": 1},
                    "size": {"width_mm": 10, "height_mm": 5},
                },
            ],
        }
    )


def test_shared_style_preserves_other_properties_and_has_one_undo():
    s = EditorSession(document())
    before = s.document.to_json()
    s.select_many(["first", "second", "third", "shape"])
    assert s.set_selection_style(font_size_pt=6, color="#123456", bold=True)
    texts = [e for e in s.document.elements if isinstance(e, TextElement)]
    assert all(
        e.style.font_size_pt == 6 and e.style.color == "#123456" and e.style.bold for e in texts
    )
    assert len(s._undo) == 1
    assert s.undo() and s.document.to_json() == before
    assert s.redo()
    assert all(s.find(eid).style.font_size_pt == 6 for eid in ("first", "second", "third"))


def test_bulk_style_skips_locked_and_non_text_and_invalid_style_is_atomic():
    s = EditorSession(document())
    s.find("second").locked = True
    before = s.document.to_json()
    s.select_many(["first", "second", "shape"])
    with pytest.raises(ValueError):
        s.set_selection_style(font_size_pt=float("nan"))
    assert s.document.to_json() == before and not s.can_undo
    s.set_selection_style(font_size_pt=10)
    assert s.find("first").style.font_size_pt == 10
    assert s.find("second").style.font_size_pt == 8
    assert s.find("third").style.font_size_pt == 9
    assert s.find("shape").type == "rectangle"


def test_merge_reading_order_content_style_bounds_pdf_and_undo(tmp_path):
    s = EditorSession(document())
    before = s.document.to_json()
    shape_before = s.find("shape").model_dump()
    s.select_many(["second", "third", "first"])
    assert s.merge_text_selection()
    merged = s.selected
    assert merged.text == "Prima\nSeconda\ncontinua\nTerza"
    assert merged.style.font_size_pt == 7
    assert merged.position.x_mm == 1 and merged.position.y_mm == 1
    assert merged.size.width_mm == 32
    assert merged.size.height_mm >= 18
    assert not merged.field and not merged.locked
    assert len(s.document.elements) == 2 and s.find("shape").model_dump() == shape_before
    assert s.selected_ids == {merged.id}
    assert not validate_rendered_text(s.document, {})
    path = tmp_path / "merged.pdf"
    PdfService().generate(s.document, {}, str(path))
    text = PdfReader(path).pages[0].extract_text()
    assert all(word in text for word in ("Prima", "Seconda", "continua", "Terza"))
    merged_id = merged.id
    assert len(s._undo) == 1
    assert s.undo() and s.document.to_json() == before
    assert s.redo() and s.find(merged_id).text == merged.text
    assert s.find("shape").model_dump() == shape_before


def test_merge_preserves_bindings_without_baking_private_values():
    s = EditorSession(document())
    s.find("first").field, s.find("first").text = "paziente", None
    s.find("second").text = "Medico: {{medico}}"
    s.select_many(["second", "first"])
    s.merge_text_selection()
    assert s.selected.text == "{{paziente}}\nMedico: {{medico}}"
    assert (
        resolve_text(s.selected.text, {"paziente": "Persona A", "medico": "Medico B"})
        == "Persona A\nMedico: Medico B"
    )
    assert "Persona A" not in s.document.to_json()


@pytest.mark.parametrize("ids", [["first"], ["first", "shape"], ["first", "second"]])
def test_invalid_or_locked_merge_never_removes_items(ids):
    s = EditorSession(document())
    s.find("second").locked = True
    s.select_many(ids)
    before = s.document.to_json()
    assert not s.can_merge_text_selection()
    with pytest.raises(ValueError):
        s.merge_text_selection()
    assert s.document.to_json() == before and not s.can_undo


def test_long_merge_keeps_every_character_and_reports_overflow():
    s = EditorSession(document())
    s.find("first").text = "Contenuto da mantenere. " * 300
    s.select_many(["first", "second"])
    expected = s.find("first").text + "\n" + s.find("second").text
    s.merge_text_selection()
    assert s.selected.text == expected
    assert s.selected.position.y_mm + s.selected.size.height_mm <= 40
    assert any(i.severity == "error" for i in validate_rendered_text(s.document, {}))


def event(value):
    return SimpleNamespace(control=SimpleNamespace(value=value))


def test_ui_font_controls_apply_to_whole_selection_and_merge_button_works():
    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(MagicMock())
        editor.session.replace_document(document())
        editor._multi_select("first", True)
        editor._multi_select("second", True)
        fields = editor._text_fields(editor.session.selected)
        fields[4].controls[0].on_submit(event("6,5"))
        assert all(
            editor.session.find(eid).style.font_size_pt == 6.5 for eid in ("first", "second")
        )
        assert editor.session.find("third").style.font_size_pt == 9
        fields = editor._text_fields(editor.session.selected)
        fields[0].on_select(event("Courier"))
        fields = editor._text_fields(editor.session.selected)
        fields[1].on_submit(event("#135790"))
        fields = editor._text_fields(editor.session.selected)
        fields[4].controls[1].on_select(event("right"))
        fields = editor._text_fields(editor.session.selected)
        fields[5].controls[0].on_change(event(True))
        fields = editor._text_fields(editor.session.selected)
        fields[5].controls[1].on_change(event(True))
        for eid in ("first", "second"):
            style = editor.session.find(eid).style
            assert (style.font_family, style.color, style.alignment, style.bold, style.italic) == (
                "Courier",
                "#135790",
                "right",
                True,
                True,
            )
        editor._refresh_properties()
        assert editor.properties.controls[0].value == "2 elementi selezionati"
        button = editor._merge_button()
        assert not button.disabled
        button.on_click(None)
        assert editor.session.selected.text == "Prima\nSeconda\ncontinua"
        assert len(editor.session.document.elements) == 3
        assert isinstance(editor.session.selected, TextElement)
        editor._refresh_properties()
        text_field = editor._text_fields(editor.session.selected)[3]
        assert not text_field.disabled
        text_field.value = "Testo unito modificato"
        text_field.on_blur(SimpleNamespace(control=text_field))
        assert editor.session.selected.text == "Testo unito modificato"


def test_queued_font_callback_does_not_modify_a_different_selection():
    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(MagicMock())
        editor.session.replace_document(document())
        editor.session.select_many(["first", "second"])
        fields = editor._text_fields(editor.session.selected)
        editor.session.select("second")
        fields[4].controls[0].on_blur(event("15"))
        fields[0].on_select(event("Courier"))
        assert editor.session.find("second").style.font_size_pt == 8
        assert editor.session.find("second").style.font_family == "Helvetica"

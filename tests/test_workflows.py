from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pypdf import PdfReader

from labgale_labels.core.document import LabelDocument
from labgale_labels.core.editor import EditorSession, starter_document
from labgale_labels.core.elements import GraphicElement
from labgale_labels.core.label_data import LabelData
from labgale_labels.core.render_validation import validate_rendered_text
from labgale_labels.core.text_bindings import resolve_text
from labgale_labels.printing.pdf_service import PdfService
from labgale_labels.printing.profile import PrintProfile
from labgale_labels.templates.builtin import builtin_template, nbp_demo_values
from labgale_labels.templates.library import TemplateLibrary
from labgale_labels.ui.app import LabelsEditor


def test_exact_geometry_does_not_snap_other_values():
    s = EditorSession(builtin_template("magistrale_nbp_57x31"))
    e = s.document.elements[0]
    s.set_geometry(
        e.id, x=e.position.x_mm, y=e.position.y_mm, width=50.123, height=e.size.height_mm
    )
    assert e.position.y_mm == 0.7
    assert e.size.width_mm == 50.123


def test_resize_does_not_jump_or_change_font_and_one_undo():
    s = EditorSession(builtin_template("magistrale_nbp_57x31"))
    e = s.document.elements[0]
    before = e.model_copy(deep=True)
    s.begin_gesture(e.id)
    s.resize_to(e.id, e.size.width_mm, e.size.height_mm)
    assert e.size == before.size
    for delta in (0.5, 1, 1.5):
        s.resize_to(e.id, before.size.width_mm - delta, before.size.height_mm)
    s.end_gesture()
    assert e.size.height_mm == before.size.height_mm
    assert e.style == before.style
    s.undo()
    assert s.find(e.id).size == before.size
    assert not s.can_undo


def test_thin_line_geometry_stays_thin():
    s = EditorSession(builtin_template("magistrale_capsule_57x31"))
    e = s.find("rule_header")
    s.set_geometry(e.id, x=2, y=e.position.y_mm, width=e.size.width_mm, height=e.size.height_mm)
    assert e.size.height_mm == 0.3


def test_preview_can_be_turned_off_from_toolbar_after_closing_data_dialog():
    page = MagicMock(width=1420, height=900)
    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(page)
        layout = page.add.call_args.args[0]
        toolbar = layout.controls[0].content
        preview_controls = toolbar.controls[1].content.controls
        switch = next(control for control in preview_controls if isinstance(control, ft.Switch))
        event = SimpleNamespace(control=switch)

        switch.value = True
        switch.on_change(event)
        assert editor.preview_mode and editor.properties.disabled

        editor._open_data(None)
        dialog = page.show_dialog.call_args.args[0]
        assert switch not in dialog.content.content.controls
        dialog.actions[0].on_click(None)
        page.pop_dialog.assert_called_once_with()
        assert editor.preview_mode and switch.value

        switch.value = False
        switch.on_change(event)
        assert not editor.preview_mode and not editor.properties.disabled


@pytest.mark.parametrize("scale", [5.25, 7.5, 12])
def test_resize_ui_uses_origin_and_persists_once(scale):
    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(MagicMock())
        editor.scale = scale
        editor.session.select("composition")
        editor._refresh()
        e = editor.session.selected
        width, height = e.size.width_mm, e.size.height_mm
        handle = editor.handles["x"]
        x, y = handle.left + 11, handle.top + 11
        pointer = lambda x, y: SimpleNamespace(
            global_position=SimpleNamespace(x=x, y=y), local_position=SimpleNamespace(x=x, y=y)
        )
        editor.canvas_input.on_tap_down(pointer(x, y))
        editor.canvas_input.on_pan_start(pointer(x, y))
        editor.canvas_input.on_pan_update(pointer(x - 2 * scale, y + 5 * scale))
        assert e.size.width_mm == width - 2
        assert e.size.height_mm == height
        editor.canvas_input.on_pan_end(SimpleNamespace())
        assert editor.session.undo()
        assert editor.session.selected.size.width_mm == width
        assert not editor.session.can_undo


def test_group_move_bounds_and_history():
    s = EditorSession(starter_document())
    s.select_many(["title", "usage"])
    s.group_selection()
    before = s.document.to_json()
    s.begin_gesture("title")
    s.move_to("title", 999, -999)
    s.end_gesture()
    assert s.find("title").position.x_mm == 6
    assert s.find("usage").position.x_mm == 6
    assert s.find("title").position.y_mm == 0
    assert s.find("usage").position.y_mm == 12
    s.undo()
    assert s.document.to_json() == before


def test_copy_paste_group_has_new_ids_and_group():
    s = EditorSession(starter_document())
    s.select_many(["title", "usage"])
    s.group_selection()
    old_group = s.find("title").group_id
    s.copy_selection()
    s.paste()
    assert len(s.selected_ids) == 2
    clones = [s.find(eid) for eid in s.selected_ids]
    assert clones[0].group_id == clones[1].group_id != old_group
    s.undo()
    assert len(s.document.elements) == 4


def test_magnet_has_guides_and_cancel_restores():
    s = EditorSession(starter_document())
    s.snap_to_grid = False
    s.magnetic = True
    before = s.document.to_json()
    s.begin_gesture("title")
    s.move_to("title", 2.8, 3)
    assert s.find("title").position.x_mm == 3
    assert s.guides
    s.cancel_gesture()
    assert s.document.to_json() == before


def test_library_crud_does_not_overwrite_builtin_and_preserves_metadata(tmp_path):
    library = TemplateLibrary(tmp_path)
    original = builtin_template("magistrale_nbp_57x31")
    path, saved = library.save(original)
    assert saved.template_id != original.template_id
    assert saved.created_at and saved.modified_at
    assert len(library.entries()) == 1
    library.rename(path, "Modello personale")
    assert library.entries()[0][1].name == "Modello personale"
    second_path, second = library.duplicate(path)
    assert second.template_id != saved.template_id
    library.delete(second_path)
    assert len(library.entries()) == 1
    with pytest.raises(ValueError):
        library.delete(tmp_path.parent / "outside.json")


def test_dotted_bindings_and_combined_composition():
    data = LabelData.from_documents(
        {
            "materiePrime": [{"descrizione": "Eccipiente", "quantita": 5}],
            "specialita": [{"descrizione": "Specialita", "quantita": 2}],
            "numeroProgressivo": "123",
        }
    )
    assert data.get("preparazione.numero_progressivo") == "123"
    assert "Specialita" in data.get("composizione")
    assert resolve_text("{{preparazione.numero_progressivo}}", data.values) == "123"
    assert resolve_text("{{x.__class__}}", {}) == "{{x.__class__}}"


def test_a4_pdf_multiple_pages_offsets_and_exact_size(tmp_path):
    doc = builtin_template("magistrale_nbp_57x31")
    path = tmp_path / "a4.pdf"
    PdfService().generate(
        doc,
        nbp_demo_values(),
        str(path),
        profile=PrintProfile(media="a4", copies=30, offset_x_mm=1, offset_y_mm=1),
    )
    reader = PdfReader(path)
    assert len(reader.pages) == 2
    assert float(reader.pages[0].mediabox.width) == pytest.approx(210 * 72 / 25.4, abs=0.01)
    assert reader.pages[0].extract_text().count("FARMACIA ESEMPIO") == 24
    assert reader.pages[1].extract_text().count("FARMACIA ESEMPIO") == 6


def test_operational_export_rejects_missing_data_and_bad_calibration(tmp_path):
    doc = builtin_template("magistrale_nbp_57x31")
    with pytest.raises(ValueError, match="Dato da verificare"):
        PdfService().generate(doc, {}, str(tmp_path / "invalid.pdf"), operational=True)
    with pytest.raises(ValueError, match="Offset"):
        PdfService().generate(
            doc,
            nbp_demo_values(),
            str(tmp_path / "offset.pdf"),
            profile=PrintProfile(offset_x_mm=100),
        )
    assert not (tmp_path / "offset.pdf").exists()


def test_long_word_overflow_is_rejected():
    doc = starter_document()
    data = {"nome_preparazione": "W" * 500}
    assert any(i.code == "TEXT_WIDTH_OVERFLOW" for i in validate_rendered_text(doc, data))


@pytest.mark.parametrize("kind", ["qr", "barcode"])
def test_codes_render_roundtrip_and_validate(tmp_path, kind):
    s = EditorSession(starter_document())
    s.document.elements.clear()
    s.add(kind)
    doc = LabelDocument.from_json(s.document.to_json())
    assert isinstance(doc.elements[0], GraphicElement)
    path = tmp_path / f"{kind}.pdf"
    PdfService().generate(doc, {"numero_lotto": "DEMO-001"}, str(path))
    assert len(PdfReader(path).pages) == 1
    assert any(i.code == "INVALID_GRAPHIC" for i in validate_rendered_text(doc, {}))


def test_preview_does_not_modify_document_and_ui_construction():
    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(MagicMock())
        before = editor.session.document.to_json()
        editor.preview_mode = True
        editor._refresh()
        assert editor.session.document.to_json() == before
        assert not editor.handles
        selected = editor.session.selected_id
        editor.canvas_input.on_tap_down(SimpleNamespace(local_position=SimpleNamespace(x=20, y=20)))
        assert editor.session.selected_id == selected
        assert all(node.ignore_interactions for node in editor.node_controls.values())


def test_embedded_image_roundtrip_and_pdf(tmp_path):
    import base64
    from io import BytesIO

    from PIL import Image

    image = Image.new("RGB", (30, 20), "green")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    s = EditorSession(starter_document())
    s.document.elements.clear()
    e = s.add("image")
    e.image_base64 = base64.b64encode(buffer.getvalue()).decode("ascii")
    doc = LabelDocument.from_json(s.document.to_json())
    assert doc.elements[0].image_base64 == e.image_base64
    PdfService().generate(doc, {}, str(tmp_path / "image.pdf"))
    assert len(PdfReader(tmp_path / "image.pdf").pages) == 1


def test_profile_and_metadata_survive_json_and_library(tmp_path):
    doc = starter_document()
    doc.description = "Modello laboratorio"
    doc.safety_margin_mm = 1.25
    doc.print_profile = PrintProfile(media="a4", copies=25, offset_x_mm=0.5)
    path, saved = TemplateLibrary(tmp_path).save(doc)
    loaded = LabelDocument.from_json(path.read_text())
    assert loaded.to_json_dict() == saved.to_json_dict()
    assert loaded.print_profile.copies == 25
    assert loaded.safety_margin_mm == 1.25


def test_barcode_preview_is_embedded_svg():
    from labgale_labels.core.graphics import graphic_bytes

    session = EditorSession(starter_document())
    element = session.add("barcode")
    raw = graphic_bytes(element, {"numero_lotto": "DEMO"})
    assert isinstance(raw, bytes)
    assert b"<svg" in raw

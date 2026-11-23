import pytest

from labgale_labels.core.editor import EditorSession, starter_document
from labgale_labels.core.elements import TextElement
from labgale_labels.core.validation import validate_document


def session():
    return EditorSession(starter_document())


def test_add_move_resize_snap_bounds_and_undo_redo():
    s = session()
    count = len(s.document.elements)
    element = s.add("text", x_mm=20.24, y_mm=13.26)
    assert (element.position.x_mm, element.position.y_mm) == (20.0, 13.5)
    assert len(s.document.elements) == count + 1
    s.begin_gesture(element.id)
    s.move_to(element.id, 100, -4)
    s.end_gesture()
    assert (element.position.x_mm, element.position.y_mm) == (28, 0)
    s.begin_gesture(element.id)
    s.resize_to(element.id, 900, 900)
    s.end_gesture()
    assert element.size.width_mm == pytest.approx(42)
    assert element.size.height_mm == pytest.approx(40)
    assert not validate_document(s.document)
    assert s.undo()
    assert s.find(element.id).size.height_mm == 8
    assert s.undo()
    assert s.find(element.id).position.x_mm == 20
    assert s.redo()
    assert s.find(element.id).position.x_mm == 28


def test_one_undo_per_drag_and_cancel():
    s = session()
    eid = s.document.elements[0].id
    start = s.find(eid).position.x_mm
    s.begin_gesture(eid)
    s.move_to(eid, 10, 4)
    s.move_to(eid, 12, 4)
    assert s.end_gesture()
    assert s.undo()
    assert s.find(eid).position.x_mm == start
    s.begin_gesture(eid)
    s.move_to(eid, 20, 3)
    s.cancel_gesture()
    assert s.find(eid).position.x_mm == start


def test_text_binding_style_edit_and_duplicate():
    s = session()
    el = s.add("field", field="posologia")
    assert isinstance(el, TextElement)
    assert el.field == "posologia"
    s.set_text(el.id, text="Testo libero", field=None)
    s.set_style(el.id, font_size_pt=12, bold=True, alignment="right")
    clone = s.duplicate(el.id)
    assert clone.id != el.id
    assert clone.text == "Testo libero"
    s.toggle(clone.id, "locked")
    assert not s.move_to(clone.id, 0, 0)
    assert not s.delete(clone.id)
    s.toggle(clone.id, "locked")
    assert s.delete(clone.id)
    assert not any(x.id == clone.id for x in s.document.elements)


def test_reorder_and_change_document_dimensions():
    s = session()
    eid = s.document.elements[0].id
    assert s.change_layer(eid, 1)
    assert s.document.elements[1].id == eid
    assert s.resize_document(80, 50)
    assert s.document.dimensions.width_mm == 80
    assert s.undo()
    assert s.document.dimensions.width_mm == 70


def test_reject_unknown_kind_invalid_style_and_nonfinite_input():
    s = session()
    with pytest.raises(ValueError):
        s.add("qrcode")
    el = s.add("text")
    with pytest.raises(ValueError):
        s.set_style(el.id, font_size_pt=0)
    assert s.find(el.id).style.font_size_pt == 9
    with pytest.raises(ValueError):
        s.move_to(el.id, float("nan"), 1)


def test_import_export_preserves_types_and_positions():
    s = session()
    new = s.add("rectangle")
    doc = type(s.document).from_json(s.document.to_json())
    assert doc.to_json_dict() == s.document.to_json_dict()
    assert doc.elements[0].field == "nome_preparazione"
    assert doc.elements[0].style.font_size_pt == 10
    assert doc.elements[1].stroke_width_pt == 0.5
    assert doc.elements[-1].text == "Nuovo testo" if doc.elements[-1].type == "text" else True
    s.replace_document(doc)
    assert s.find(new.id).type == "rectangle"
    assert not s.can_undo


def test_style_and_binding_survive_undo_redo_and_json():
    s = session()
    eid = s.document.elements[0].id
    assert s.find(eid).field == "nome_preparazione"
    s.set_style(eid, font_size_pt=14, italic=True)
    s.set_text(eid, text="Dicitura", field=None)
    assert s.undo()
    assert s.find(eid).field == "nome_preparazione"
    assert s.find(eid).style.font_size_pt == 14
    assert s.undo()
    assert s.find(eid).style.font_size_pt == 10
    assert not s.find(eid).style.italic
    assert s.redo()
    assert s.redo()
    assert s.find(eid).text == "Dicitura"
    assert s.find(eid).field is None


def test_validation_error_rolls_back_partial_geometry_change():
    s = session()
    eid = s.document.elements[0].id
    before = s.find(eid).size.width_mm
    with pytest.raises(ValueError):
        s.set_geometry(eid, x=float("nan"), y=1, width=30, height=5)
    assert s.find(eid).size.width_mm == before

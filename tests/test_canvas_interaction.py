from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import flet as ft
import pytest

from labgale_labels.core.editor import EditorSession, starter_document
from labgale_labels.core.interaction import InteractionState, handle_hit, hit_test
from labgale_labels.ui.app import LabelsEditor


def event(x, y, **kwargs):
    return SimpleNamespace(
        local_position=SimpleNamespace(x=x, y=y),
        global_position=SimpleNamespace(x=x, y=y),
        **kwargs,
    )


def editor():
    result = LabelsEditor(MagicMock())
    result.fit_active = False
    return result


@pytest.mark.parametrize("kind", ["text", "field", "rectangle", "line", "image", "qr", "barcode"])
@pytest.mark.parametrize("scale", [5.25, 7.5, 12])
def test_model_hit_testing_all_element_types_and_zoom(kind, scale):
    session = EditorSession(starter_document())
    session.document.elements.clear()
    element = session.add(kind, x_mm=2, y_mm=2)
    x = (element.position.x_mm + element.size.width_mm / 2) * scale
    y = (element.position.y_mm + element.size.height_mm / 2) * scale
    assert hit_test(session.document, x, y, scale) == element.id
    element.locked = True
    assert hit_test(session.document, x, y, scale) == element.id
    element.visible = False
    assert hit_test(session.document, x, y, scale) is None


def test_hit_test_topmost_and_empty_rectangle_interior():
    session = EditorSession(starter_document())
    session.document.elements.clear()
    lower = session.add("rectangle", x_mm=2, y_mm=2)
    upper = session.add("rectangle", x_mm=2, y_mm=2)
    assert upper.fill_color is None
    assert hit_test(session.document, 40, 40, 7.5) == upper.id
    upper.visible = False
    assert hit_test(session.document, 40, 40, 7.5) == lower.id
    assert hit_test(session.document, -1, 0, 7.5) is None


def test_thin_line_has_mouse_target_without_geometry_change():
    session = EditorSession(starter_document())
    element = session.find("rule")
    element.size.height_mm = 0.1
    y = (element.position.y_mm + 0.05) * 7.5
    assert hit_test(session.document, 50, y + 4, 7.5) == element.id
    assert element.size.height_mm == 0.1


def test_nearest_resize_grip_wins_when_targets_overlap():
    assert handle_hit({"x": (0, 0), "both": (4, 4)}, 2, 2) == "x"
    assert handle_hit({"x": (0, 0), "both": (4, 4)}, 20, 20) == "both"


def test_tap_pan_recognizer_cancel_does_not_erase_selection():
    with patch.object(ft.Control, "update"):
        ui = editor()
        point = event(30, 100)
        ui.canvas_input.on_tap_down(point)
        eid = ui.session.selected_id
        assert eid
        ui.canvas_input.on_pan_cancel(SimpleNamespace())
        assert ui.interaction.state == InteractionState.SELECTING
        ui.canvas_input.on_tap(point)
        assert ui.session.selected_id == eid
        assert ui.handles
        assert ui.interaction.state == InteractionState.IDLE
        assert not ui.session.can_undo


def test_tap_without_tap_down_still_selects():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui.canvas_input.on_tap(event(30, 100))
        assert ui.session.selected_id == "composition"
        ui.canvas_input.on_tap(event(0, 0))
        assert ui.session.selected_id is None


def test_drag_from_unselected_object_is_one_gesture_and_cancel_rolls_back():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui.session.snap_to_grid = False
        before = ui.session.document.to_json()
        ui.canvas_input.on_tap_down(event(30, 100))
        ui.canvas_input.on_pan_start(event(30, 100))
        ui.canvas_input.on_pan_start(event(30, 100))  # duplicate start must be harmless
        assert ui.interaction.state == InteractionState.DRAGGING
        for y in (104, 108, 112):
            ui.canvas_input.on_pan_update(event(30, y))
        ui.canvas_input.on_pan_end(SimpleNamespace())
        assert ui.session.can_undo
        assert ui.session.undo()
        assert ui.session.document.to_json() == before
        assert not ui.session.can_undo
        ui.canvas_input.on_tap_down(event(30, 100))
        ui.canvas_input.on_pan_start(event(30, 100))
        ui.canvas_input.on_pan_update(event(30, 115))
        ui.canvas_input.on_pan_cancel(SimpleNamespace())
        assert ui.session.document.to_json() == before
        assert ui.interaction.state == InteractionState.IDLE


def test_locked_object_is_selected_but_cannot_drag():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui.session.find("composition").locked = True
        before = ui.session.document.to_json()
        ui.canvas_input.on_tap_down(event(30, 100))
        ui.canvas_input.on_pan_start(event(30, 100))
        ui.canvas_input.on_pan_update(event(40, 110))
        ui.canvas_input.on_pan_end(SimpleNamespace())
        assert ui.session.selected_id == "composition"
        assert ui.session.document.to_json() == before
        assert not ui.handles
        assert ui.context_bar.disabled


def test_pan_moves_view_only_and_escape_restores_it():
    with patch.object(ft.Control, "update"):
        ui = editor()
        before = ui.session.document.to_json()
        ui._choose_tool("pan")
        ui.viewport_input.on_tap_down(event(100, 100))
        ui.viewport_input.on_pan_start(event(100, 100))
        ui.viewport_input.on_pan_update(event(125, 130))
        assert (ui.pan_x, ui.pan_y) == (25, 30)
        assert ui.session.document.to_json() == before
        ui._keyboard(SimpleNamespace(key="Escape", ctrl=False, meta=False, shift=False))
        assert (ui.pan_x, ui.pan_y) == (0, 0)
        assert not ui.session.can_undo


def test_shortcuts_do_not_delete_or_undo_while_typing():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui.session.select("composition")
        ui._refresh()
        ui._focus_canvas = False
        before = ui.session.document.to_json()
        for key, ctrl in [
            ("Backspace", False),
            ("Delete", False),
            ("d", True),
            ("z", True),
            ("s", True),
        ]:
            ui._keyboard(SimpleNamespace(key=key, ctrl=ctrl, meta=False, shift=False))
        assert ui.session.document.to_json() == before


def test_hidden_document_fields_can_sync_after_undo_without_mount():
    with patch.object(ft.Control, "update"):
        ui = editor()
    # Deliberately do not patch update: these controls are not attached to a real
    # Page, just like the hidden document and print dialogs after closing them.
    ui._sync_document_fields()


def test_context_bar_and_layer_selection_are_synchronised():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        assert any(isinstance(control, ft.Dropdown) for control in ui.context_bar.controls)
        ui._show_right_tab("layers")
        assert ui.right_body.content is ui.layers
        ui._select("rule_header")
        assert not any(isinstance(control, ft.Dropdown) for control in ui.context_bar.controls)
        assert ui.session.selected_id == "rule_header"


def test_repeated_viewport_layout_does_not_reset_pan_or_zoom():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui.fit_active = True
        ui.pan_x, ui.pan_y = 40, 25
        scale = ui.scale
        ui._viewport_size(SimpleNamespace(width=ui.viewport_width, height=ui.viewport_height))
        assert (ui.pan_x, ui.pan_y) == (40, 25)
        assert ui.scale == scale


def test_physical_document_and_pdf_unaffected_by_view_zoom(tmp_path):
    from pypdf import PdfReader

    from labgale_labels.printing.pdf_service import PdfService
    from labgale_labels.templates.builtin import magistrale_demo_values

    with patch.object(ft.Control, "update"):
        ui = editor()
        before = ui.session.document.to_json()
        ui._zoom_by(1.5)
        ui._fit_zoom()
        assert ui.session.document.to_json() == before
        output = tmp_path / "physical.pdf"
        PdfService().generate(ui.session.document, magistrale_demo_values(), str(output))
        page = PdfReader(output).pages[0]
        assert float(page.mediabox.width) == pytest.approx(57 * 72 / 25.4, abs=0.01)
        assert float(page.mediabox.height) == pytest.approx(31 * 72 / 25.4, abs=0.01)


def test_duplicate_undo_redo_shortcuts_and_save_dispatch():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        count = len(ui.session.document.elements)
        shortcut = lambda key, shift=False: SimpleNamespace(
            key=key, ctrl=True, meta=False, shift=shift
        )
        ui._keyboard(shortcut("d"))
        assert len(ui.session.document.elements) == count + 1
        ui._keyboard(shortcut("z"))
        assert len(ui.session.document.elements) == count
        ui._keyboard(shortcut("z", True))
        assert len(ui.session.document.elements) == count + 1
        ui._save_library = MagicMock()
        ui._keyboard(shortcut("s"))
        ui._save_library.assert_called_once()


def test_locked_element_cannot_be_renamed_or_reordered():
    session = EditorSession(starter_document())
    session.find("title").locked = True
    before = session.document.to_json()
    assert not session.rename_element("title", "Changed")
    assert not session.change_layer("title", 1)
    assert session.document.to_json() == before


def test_image_numeric_resize_can_keep_proportions():
    with patch.object(ft.Control, "update"):
        ui = editor()
        image = ui.session.add("image", x_mm=0, y_mm=0)
        ratio = image.size.width_mm / image.size.height_mm
        field = ui._number_input("L mm", image.size.width_mm, "width")
        field.value = "21"
        field.on_submit(SimpleNamespace(control=field))
        assert image.size.width_mm == 21
        assert image.size.width_mm / image.size.height_mm == pytest.approx(ratio)


def test_backspace_clears_deleted_id_and_ignores_queued_checkbox_event():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        index = [e.id for e in reversed(ui.session.document.elements)].index("composition")
        old_checkbox = ui.layers.controls[-1].controls[index].content.controls[0]
        ui._keyboard(SimpleNamespace(key="Backspace", ctrl=False, meta=False, shift=False))
        assert "composition" not in {e.id for e in ui.session.document.elements}
        assert ui.session.selected_id is None
        assert ui.session.selected_ids == set()
        assert not ui.handles
        assert "Elemento non trovato" not in ui.status.value
        old_checkbox.value = False
        old_checkbox.on_change(SimpleNamespace(control=old_checkbox))
        ui._select("composition")  # queued selection of the removed row
        ui._layer_toggle("composition", "visible")
        ui._layer("composition", 1)
        assert ui.session.selected_ids == set()
        ui._keyboard(SimpleNamespace(key="Backspace", ctrl=False, meta=False, shift=False))
        assert ui.session.undo()
        assert ui.session.find("composition")
        ui._refresh()


def test_delete_and_redo_prune_multi_selection_keep_remaining_elements():
    session = EditorSession(starter_document())
    session.select_many(["usage", "title"])
    session.delete("title")
    assert session.selected_id == "usage"
    assert session.selected_ids == {"usage"}
    session.undo()
    session.select_many(["usage", "title"])
    session.redo()
    assert session.selected_id == "usage"
    assert session.selected_ids == {"usage"}


def test_pan_tool_removes_all_child_pan_recognizers_and_autofit():
    with patch.object(ft.Control, "update"):
        ui = editor()
        before = ui.session.document.to_json()
        ui.fit_active = True
        ui._choose_tool("pan")
        assert ui.canvas_wrapper.ignore_interactions
        for name in (
            "on_tap_down",
            "on_tap",
            "on_pan_start",
            "on_pan_update",
            "on_pan_end",
            "on_pan_cancel",
        ):
            assert getattr(ui.canvas_input, name) is None
        ui.viewport_input.on_tap_down(event(100, 100))
        ui.viewport_input.on_pan_start(event(100, 100))
        ui.viewport_input.on_pan_update(event(140, 125))
        ui.viewport_input.on_pan_end(SimpleNamespace())
        assert (ui.pan_x, ui.pan_y) == (40, 25)
        assert not ui.fit_active
        ui._viewport_size(
            SimpleNamespace(width=ui.viewport_width + 1, height=ui.viewport_height + 1)
        )
        assert (ui.pan_x, ui.pan_y) == (40, 25)
        assert ui.session.document.to_json() == before
        assert not ui.session.can_undo
        ui._choose_tool("select")
        assert not ui.canvas_wrapper.ignore_interactions
        assert ui.canvas_input.on_pan_cancel is not None


def test_pan_click_and_cancel_leave_no_active_gesture():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._choose_tool("pan")
        ui.viewport_input.on_tap_down(event(100, 100))
        ui.viewport_input.on_tap(SimpleNamespace())
        assert ui.interaction.state == InteractionState.IDLE
        ui.viewport_input.on_tap_down(event(100, 100))
        ui.viewport_input.on_pan_start(event(100, 100))
        ui.viewport_input.on_pan_update(event(120, 130))
        ui.viewport_input.on_pan_cancel(SimpleNamespace())
        assert (ui.pan_x, ui.pan_y) == (0, 0)
        assert ui.interaction.state == InteractionState.IDLE


def test_actual_nested_text_field_focus_protects_selection_from_backspace():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        text_field = ui.properties.controls[2].controls[0].controls[0]
        assert isinstance(text_field, ft.TextField)
        assert text_field.label == "Testo"
        assert text_field.on_focus is not None
        before = ui.session.document.to_json()
        text_field.on_focus(SimpleNamespace(control=text_field))
        for key in ("Backspace", "Delete", "ArrowLeft"):
            ui._keyboard(SimpleNamespace(key=key, ctrl=False, meta=False, shift=False))
            ui._canvas_key(SimpleNamespace(key=key, shift=False))
        assert ui.session.document.to_json() == before
        assert ui.session.selected_id == "composition"
        text_field.value = "Composizione modificata"
        text_field.on_blur(SimpleNamespace(control=text_field))
        assert ui.session.find("composition").text == "Composizione modificata"
        assert not ui._focus_canvas
        ui.canvas_input.on_tap_down(event(30, 100))
        ui.canvas_input.on_tap(event(30, 100))
        ui._keyboard(SimpleNamespace(key="Backspace", ctrl=False, meta=False, shift=False))
        assert "composition" not in {element.id for element in ui.session.document.elements}


def test_nested_number_field_and_binding_selector_receive_focus_handlers():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        number = ui.properties.controls[1].controls[0].controls[0].controls[0]
        assert isinstance(number, ft.TextField)
        assert number.on_focus is not None
        number.on_focus(SimpleNamespace(control=number))
        assert not ui._focus_canvas
        ui._focus_canvas = True
        binding = ui.properties.controls[3].controls[0].controls[0]
        assert isinstance(binding, ft.Dropdown)
        assert binding.on_focus is not None
        binding.on_focus(SimpleNamespace(control=binding))
        assert not ui._focus_canvas


def test_text_blur_after_deselection_saves_to_original_element():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        text_field = ui.properties.controls[2].controls[0].controls[0]
        text_field.on_focus(SimpleNamespace(control=text_field))
        text_field.value = "Prova AB"
        ui._deselect()  # actual Flet order: pointer-down precedes the blur event
        text_field.on_blur(SimpleNamespace(control=text_field))
        assert ui.session.find("composition").text == "Prova AB"
        assert ui.session.selected_id is None
        assert len(ui.session.document.elements) == 16
        assert ui.session.undo()
        ui._refresh()
        assert ui.session.find("composition").text != "Prova AB"


def test_old_text_blur_does_not_write_to_replacement_document():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        text_field = ui.properties.controls[2].controls[0].controls[0]
        text_field.value = "Old draft"
        ui.session.replace_document(ui.session.document)
        text_field.on_blur(SimpleNamespace(control=text_field))
        assert ui.session.find("composition").text != "Old draft"


def test_live_text_draft_survives_unmount_without_any_blur_event():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        text_field = ui.properties.controls[2].controls[0].controls[0]
        text_field.on_focus(SimpleNamespace(control=text_field))
        text_field.value = "Prova ABC"
        text_field.on_change(SimpleNamespace(control=text_field))
        text_field.value = "Prova AB"
        text_field.on_change(SimpleNamespace(control=text_field))
        assert not ui.session.can_undo
        ui._deselect()  # removes the input; the real client may never deliver blur
        assert ui.session.find("composition").text == "Prova AB"
        assert len(ui.session.document.elements) == 16
        assert ui.session.undo()
        assert not ui.session.can_undo
        assert ui.session.find("composition").text != "Prova AB"


def test_trackpad_is_excluded_from_element_gesture_recognition():
    with patch.object(ft.Control, "update"):
        ui = editor()
        assert ft.PointerDeviceType.TRACKPAD not in ui.canvas_input.allowed_devices
        assert ft.PointerDeviceType.MOUSE in ui.canvas_input.allowed_devices
        before = ui.session.document.to_json()
        pointer = event(30, 100, kind=ft.PointerDeviceType.TRACKPAD)
        ui._canvas_down(pointer)
        ui._canvas_tap(pointer)
        ui._canvas_pan_start(pointer)
        ui._canvas_pan_update(event(60, 150))
        assert ui.session.selected_id is None
        assert ui.session.document.to_json() == before
        assert not ui.session.can_undo


def test_trackpad_pan_moves_view_keeps_selection_and_text_focus():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        before = ui.session.document.to_json()
        ui._focus_canvas = False
        ui.viewport_input.on_pan_start(event(100, 100, kind=ft.PointerDeviceType.TRACKPAD))
        ui.viewport_input.on_pan_update(event(120, 140))
        ui.viewport_input.on_pan_end(SimpleNamespace())
        assert (ui.pan_x, ui.pan_y) == (20, 40)
        assert ui.session.selected_id == "composition"
        assert ui.session.document.to_json() == before
        assert not ui.session.can_undo
        assert not ui._focus_canvas
        assert ui.tool == "select"


def test_trackpad_scroll_moves_only_view_and_preserves_selected_element():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._select("composition")
        before = ui.session.document.to_json()
        ui.viewport_input.on_scroll(SimpleNamespace(scroll_delta=SimpleNamespace(x=5, y=40)))
        assert (ui.pan_x, ui.pan_y) == (-5, -40)
        assert ui.session.document.to_json() == before
        assert ui.session.selected_ids == {"composition"}
        assert not ui.session.can_undo


def test_trackpad_cannot_interrupt_active_element_drag():
    with patch.object(ft.Control, "update"):
        ui = editor()
        ui._canvas_down(event(30, 100, kind=ft.PointerDeviceType.MOUSE))
        ui._canvas_pan_start(event(30, 100, kind=ft.PointerDeviceType.MOUSE))
        assert ui.interaction.state == InteractionState.DRAGGING
        ui._viewport_pan_start(event(100, 100, kind=ft.PointerDeviceType.TRACKPAD))
        ui._viewport_scroll(SimpleNamespace(scroll_delta=SimpleNamespace(x=5, y=40)))
        assert ui.interaction.state == InteractionState.DRAGGING
        assert (ui.pan_x, ui.pan_y) == (0, 0)
        ui._cancel_drag()

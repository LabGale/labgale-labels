from types import SimpleNamespace

import pytest

from labgale_labels.core.label_data import LabelData
from labgale_labels.core.render_validation import validate_rendered_text
from labgale_labels.core.validation import validate_document
from labgale_labels.templates.builtin import builtin_template, nbp_demo_values
from labgale_labels.ui.app import LabelsEditor


@pytest.mark.parametrize("kind", ["magistrale", "officinale", "istruzioni"])
def test_nbp_templates_fit_and_reject_long_composition(kind):
    doc = builtin_template(f"{kind}_nbp_57x31")
    assert (doc.dimensions.width_mm, doc.dimensions.height_mm) == (57, 31)
    assert not validate_document(doc)
    data = nbp_demo_values()
    assert not validate_rendered_text(doc, data)
    if kind != "istruzioni":
        data["composizione_etichetta"] = "composizione lunga " * 200
        assert any(i.code == "TEXT_OVERFLOW" for i in validate_rendered_text(doc, data))


def test_label_composition_is_explicit_and_not_inferred_from_specialty_mass():
    order = {"specialita": [{"descrizione": "Farmaco", "quantita": 0.304}]}
    assert LabelData.from_documents(order).get("composizione_etichetta") == ""
    order["composizioneEtichetta"] = "Attivo 5 mg per capsula; eccipienti: lattosio"
    assert (
        LabelData.from_documents(order).get("composizione_etichetta")
        == order["composizioneEtichetta"]
    )


def test_click_highlights_text_box_and_refreshes_selection():
    from unittest.mock import MagicMock, patch

    import flet as ft

    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(MagicMock())
        element = editor.session.document.elements[0]
        point = SimpleNamespace(
            x=(element.position.x_mm + 1) * editor.scale,
            y=(element.position.y_mm + 0.5) * editor.scale,
        )
        editor.canvas_input.on_tap_down(
            SimpleNamespace(local_position=point, global_position=point)
        )
        assert editor.session.selected_id == element.id
        assert editor.selection_overlay.controls
        assert editor.selection_overlay.controls[0].border is not None
        assert editor.handles

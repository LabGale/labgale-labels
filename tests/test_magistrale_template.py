"""Privacy-safe template, physical PDF and pointer math regression tests."""

from types import SimpleNamespace

import pytest

from labgale_labels.core.field_registry import FIELD_REGISTRY
from labgale_labels.core.gestures import PointerOrigin
from labgale_labels.core.label_data import LabelData
from labgale_labels.core.render_validation import validate_rendered_text
from labgale_labels.core.text_bindings import preview_text, resolve_text
from labgale_labels.core.validation import validate_document
from labgale_labels.printing.pdf_service import PdfService
from labgale_labels.templates.builtin import magistrale_capsule_template, magistrale_demo_values


def pointer(x, y):
    return SimpleNamespace(global_position=SimpleNamespace(x=x, y=y))


def test_drag_relative_to_start_does_not_accumulate():
    start = PointerOrigin.from_event(pointer(100, 60))
    for i in range(100):
        delta = start.millimetres(pointer(115, 75), 7.5)
        assert delta == pytest.approx((2, 2))
    assert start.millimetres(pointer(100, 60), 7.5) == (0.0, 0.0)
    assert start.millimetres(pointer(85, 45), 7.5) == (-2.0, -2.0)
    assert start.millimetres(pointer(115, 75), 5.25) == pytest.approx((15 / 5.25, 15 / 5.25))


def test_gesture_fallback_delta_is_not_accumulated():
    no_global = SimpleNamespace(global_position=None)
    origin = PointerOrigin.from_event(no_global)
    event = SimpleNamespace(global_position=None, global_delta=SimpleNamespace(x=7.5, y=15))
    assert origin.millimetres(event, 7.5) == (1, 2)
    assert origin.millimetres(event, 7.5) == (1, 2)
    with pytest.raises(ValueError):
        origin.millimetres(event, 0)


def test_dynamic_text_is_not_evaluated_as_python():
    assert (
        resolve_text(
            "N. {{numero_lotto}} - {{prezzo_visualizzato}}",
            {"numero_lotto": "363-2026", "prezzo_visualizzato": ""},
        )
        == "N. 363-2026 - "
    )
    assert preview_text("Paziente: {{paziente}}", FIELD_REGISTRY) == "Paziente: «Paziente»"
    assert resolve_text("{{x.__class__}}", {"x": "test"}) == "{{x.__class__}}"


def test_template_builtin_is_editable_in_mm_with_no_personal_data():
    document = magistrale_capsule_template()
    assert document.dimensions.width_mm == 57
    assert document.dimensions.height_mm == 31
    assert len(document.elements) >= 14
    serialized = document.to_json()
    assert "Cenerelli" not in serialized
    assert "Del Negro" not in serialized
    assert "3498818295" not in serialized
    assert "{{paziente}}" in serialized
    assert "{{medico}}" in serialized
    assert not validate_document(document)


def sample_order():
    return {
        "numeroProgressivo": "363-2026",
        "dataPreparazione": "2026-11-06",
        "scadenza": "2027-05-05",
        "formaFarmaceutica": "CAPSULE",
        "numeroUnita": 60,
        "unitaMisura": "g",
        "prezzoMagistrale": "",
        "datiRicetta": {
            "paziente": "PAZIENTE_TEST",
            "medico": "MEDICO_TEST",
            "posologia": "secondo posologia medica",
        },
        "materiePrime": [
            {
                "descrizione": "LATTOSIO SPRAY DRIED PH.EUR.",
                "quantitaPrecisione": "14.5",
                "quantita": 14.5,
                "unitaMisura": "g",
            },
            {
                "descrizione": "CAPSULE N. 2 BIANCO/ROSSO",
                "quantitaPrecisione": "60",
                "quantita": 60,
                "unitaMisura": "pz",
            },
        ],
        "specialita": [
            {"descrizione": "CLOPIDOGREL TEVA*28CPR RIV75MG", "quantita": 0.304, "unitaMisura": "g"}
        ],
        "avvertenze": "Tenere fuori dalla portata dei bambini\nConservare al riparo dalla luce\nTenere lontano da fonti di calore\nNon disperdere nell'ambiente",
        "uso": "USO ORALE",
    }


def test_record_mapping_includes_specialita_and_per_capsule_quantities():
    data = LabelData.from_documents(sample_order())
    assert data.get("contenuto") == "60 CAPSULE"  # not 60 g
    assert data.get("composizione_per_unita") == (
        "LATTOSIO SPRAY DRIED PH.EUR. (0.24166667 g); "
        "CAPSULE N. 2 BIANCO/ROSSO (1 pz); "
        "CLOPIDOGREL TEVA*28CPR RIV75MG (0.0050666667 g)"
    )
    assert data.get("data_preparazione_breve") == "06/11/26"
    assert data.get("data_scadenza_breve") == "05/05/27"
    assert data.get("prezzo_visualizzato") == ""  # price in attached PDF only


def test_per_unit_is_not_assumed_for_non_capsule_formulations():
    work = sample_order()
    work["formaFarmaceutica"] = "CREMA"
    assert LabelData.from_documents(work).get("composizione_per_unita") == ""


def test_example_price_only_when_present_in_work_order():
    work = sample_order()
    work["prezzoMagistrale"] = "30,87"
    assert LabelData.from_documents(work).get("prezzo_visualizzato") == "Prezzo: € 30,87"


def test_demo_renders_complete_pdf_and_has_no_real_patient(tmp_path):
    document = magistrale_capsule_template()
    demo = magistrale_demo_values()
    assert not validate_rendered_text(document, demo)
    assert "Cenerelli" not in str(demo)
    output = tmp_path / "magistrale-demo.pdf"
    PdfService().generate(document, demo, str(output))
    assert output.exists() and output.stat().st_size > 700


def test_long_field_causes_pdf_error_instead_of_clipping(tmp_path):
    document = magistrale_capsule_template()
    demo = magistrale_demo_values()
    demo["paziente"] = "Paziente-" * 100
    errors = validate_rendered_text(document, demo)
    assert any(e.code == "TEXT_OVERFLOW" and e.element_id == "patient_doctor" for e in errors)
    with pytest.raises(ValueError, match="patient_doctor"):
        PdfService().generate(document, demo, str(tmp_path / "bad.pdf"))

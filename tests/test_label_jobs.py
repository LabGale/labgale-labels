import json
import subprocess
import sys
import time
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pypdf import PdfReader

from labgale_labels.integration.contract import (
    MAX_BYTES,
    PROTOCOL_VERSION,
    LabelItem,
    LabelJob,
)
from labgale_labels.printing.job_service import CAPTIONS, generate_job, job_template, plan_job
from labgale_labels.printing.profile import PrintProfile
from labgale_labels.ui.app import LabelsEditor


def item(**updates):
    values = {
        "farmacia_nome": "Farmacia Prova",
        "farmacia_indirizzo": "Via Roma 1",
        "farmacia_telefono": "000000",
        "nome_preparazione": "Capsule",
        "numero_lotto": "12-2026",
        "data_preparazione": "11/11/26",
        "data_scadenza": "11/12/26",
        "medico": "Medico Test",
        "contenuto": "60 capsule",
        "composizione_etichetta": "Attivo: 10 mg\nEccipiente: 20 mg",
        "posologia": "Secondo prescrizione",
        "modalita_uso": "USO ORALE",
        "prezzo_visualizzato": "€ 12,50",
        "avvertenze": "Tenere fuori dalla portata dei bambini",
    }
    values.update(updates)
    return LabelItem(values)


def test_wire_roundtrip_and_no_gui_dependency():
    job = LabelJob((item(),))
    assert job.schema_version == PROTOCOL_VERSION
    assert LabelJob.from_bytes(job.to_bytes()) == job
    code = 'from labgale_labels.integration.contract import LabelJob; import sys; assert "flet" not in sys.modules; assert "pymongo" not in sys.modules'
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.mark.parametrize(
    "change",
    [
        {"schema_version": 2},
        {"schema_version": True},
        {"job_id": "../x"},
        {"single_label": 1},
        {"items": []},
        {"unknown": "secret"},
        {"expires_at": time.time() - 1000},
        {"template_id": "../file"},
    ],
)
def test_untrusted_wire_rejected_without_echo(change):
    raw = json.loads(LabelJob((item(),)).to_bytes())
    raw.update(change)
    with pytest.raises(ValueError, match="LabelJob non valido") as exc:
        LabelJob.from_bytes(json.dumps(raw).encode())
    assert "secret" not in str(exc.value)


def test_unknown_fields_and_limits():
    with pytest.raises(ValueError):
        item(mongodb_uri="secret")
    with pytest.raises(ValueError):
        LabelJob.from_bytes(b"x" * (MAX_BYTES + 1))
    with pytest.raises(ValueError):
        LabelItem(item().values, copies=True)
    with pytest.raises(ValueError):
        item(prezzo_visualizzato="")


def test_pagination_preserves_every_word_and_numbered_identity(tmp_path):
    warning = (
        "Tenere fuori dalla portata dei bambini\n" + "Avvertenza da mantenere integralmente. " * 100
    )
    i = item(avvertenze=warning)
    job = LabelJob((i,))
    doc = job_template()
    pages = plan_job(job, doc)
    assert len(pages) > 1
    joined = " ".join(" ".join(p.values["job_contenuto"] for p in pages).split())
    for key, caption in CAPTIONS.items():
        if i.values.get(key):
            assert " ".join(f"{caption}: {i.values[key]}".split()) in joined
    assert all(p.values["job_intestazione"] == "Farmacia Prova\nN. 12-2026" for p in pages)
    assert pages[-1].values["job_parte"] == f"Parte {len(pages)}/{len(pages)}"
    path = tmp_path / "job.pdf"
    generate_job(job, doc, path)
    reader = PdfReader(path)
    assert len(reader.pages) == len(pages)
    assert float(reader.pages[0].mediabox.width) == pytest.approx(57 / 25.4 * 72, abs=0.001)
    assert "12,50" in "".join(p.extract_text() for p in reader.pages)


def test_variants_copies_and_a4(tmp_path):
    first = item()
    second = LabelItem(item(numero_lotto="13-2026", prezzo_visualizzato="€ 21,00").values, copies=3)
    job = LabelJob((first, second))
    pages = plan_job(job, job_template())
    expected = sum(p.copies for p in pages)
    path = tmp_path / "copies.pdf"
    generate_job(job, job_template(), path)
    assert len(PdfReader(path).pages) == expected
    generate_job(job, job_template(), path, profile=PrintProfile(media="a4", copies=2))
    assert len(PdfReader(path).pages) < expected * 2


def test_single_label_nonbreakable_word_smallfont_and_invalid_template_block(tmp_path):
    doc = job_template()
    job = LabelJob((item(),), single_label=True)
    with pytest.raises(ValueError, match="Etichetta unica"):
        generate_job(job, doc, tmp_path / "never.pdf")
    assert not (tmp_path / "never.pdf").exists()
    with pytest.raises(ValueError, match="parola"):
        plan_job(
            LabelJob((item(avvertenze="Tenere fuori dalla portata dei bambini\n" + "X" * 500),)),
            doc,
        )
    doc.elements[1].style.font_size_pt = 5
    with pytest.raises(ValueError, match="6 pt"):
        plan_job(LabelJob((item(),)), doc)
    doc.elements[1].field = "composizione"
    with pytest.raises(ValueError, match="flusso"):
        plan_job(LabelJob((item(),)), doc)


def test_editor_real_preview_does_not_persist_job_in_template():
    job = LabelJob((item(paziente="Paziente privato"),))
    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(MagicMock(), job=job)
        assert editor.preview_mode and editor.real_data
        assert editor._current_values()["prezzo_visualizzato"] == "€ 12,50"
        assert "Paziente privato" not in editor.session.document.to_json()
        assert editor._job_error is None
        editor._job_turn(1)
        assert editor.job_page_index == 1


def test_real_pipe_no_sensitive_argv_or_files(tmp_path):
    code = (
        "from labgale_labels.integration.transport import receive_job; "
        "j=receive_job(); print(j.job_id, flush=True)"
    )
    job = LabelJob((item(),))
    result = subprocess.run(
        [sys.executable, "-c", code],
        input=job.to_bytes(),
        capture_output=True,
        timeout=5,
        cwd=tmp_path,
        check=True,
    )
    assert result.stdout.strip().decode() == job.job_id
    assert list(tmp_path.iterdir()) == []
    bad = subprocess.run(
        [sys.executable, "-c", code],
        input=b'{"password":"secret"}',
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert bad.returncode != 0 and b"secret" not in bad.stderr


def test_pipe_timeout():
    code = "from labgale_labels.integration.transport import receive_job; receive_job(timeout=.05)"
    child = subprocess.Popen(
        [sys.executable, "-c", code],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert child.wait(timeout=3) != 0
    finally:
        child.stdin.close()
        child.stdout.close()
        child.stderr.close()


@pytest.mark.parametrize(
    "change",
    [
        {"data_preparazione": "31/02/26"},
        {"data_scadenza": "01/01/20"},
        {"avvertenze": "Non sufficiente"},
    ],
)
def test_semantic_input_validation(change):
    with pytest.raises(ValueError):
        item(**change)


def test_duplicate_json_keys_and_unicode_pdf_block():
    payload = LabelJob((item(),)).to_bytes()
    payload = payload.replace(b'"schema_version": 1', b'"schema_version": 1, "schema_version": 1')
    with pytest.raises(ValueError):
        LabelJob.from_bytes(payload)
    with pytest.raises(ValueError, match="caratteri"):
        plan_job(LabelJob((item(posologia="Testo α"),)), job_template())


def test_acknowledgement_identifies_protocol_and_job():
    from labgale_labels.integration import transport

    job = LabelJob((item(),))
    with (
        patch.dict("os.environ", {"LABGALE_LABELS_PROTOCOL_ACK": "1"}),
        patch.object(transport, "_inherited_fd", return_value=1),
        patch.object(transport.os, "write") as write,
    ):
        transport.acknowledge_job(job)
    write.assert_called_once_with(
        1, f"LABGALE_LABELS_JOB_OK {PROTOCOL_VERSION} {job.job_id}\n".encode("ascii")
    )

    with (
        patch.dict("os.environ", {"LABGALE_LABELS_PROTOCOL_ACK": ""}),
        patch.object(transport, "_inherited_fd", return_value=1),
        patch.object(transport.os, "write") as write,
    ):
        transport.acknowledge_job(job)
    write.assert_called_once_with(1, b"LABGALE_LABELS_JOB_OK\n")


def test_template_preference_is_catalog_id_not_path():
    from labgale_labels.printing.job_service import template_for_job

    job = LabelJob((item(),), template_id=job_template().template_id)
    assert template_for_job(job).template_id == job.template_id
    with pytest.raises(ValueError):
        template_for_job(LabelJob((item(),), template_id="missing"))


def test_copy_multiplier_limit_validates_before_output(tmp_path):
    job = LabelJob((LabelItem(item().values, copies=500),))
    path = tmp_path / "never-created.pdf"
    with pytest.raises(ValueError, match="Troppe copie"):
        generate_job(job, job_template(), path, profile=PrintProfile(copies=500))
    assert not path.exists()


def test_handshake_follows_editor_creation_and_occurs_once_on_reconnect():
    from labgale_labels.ui import app

    job = LabelJob((item(),))
    events = []

    def run_target(target):
        target(MagicMock())
        target(MagicMock())

    with (
        patch.object(app, "main", side_effect=lambda *a, **kw: events.append("editor")),
        patch.object(app.ft, "run", side_effect=run_target),
        patch(
            "labgale_labels.integration.transport.acknowledge_job",
            side_effect=lambda job: events.append(("ack", job.job_id)),
        ),
    ):
        app.run(job=job)
    assert events == ["editor", ("ack", job.job_id), "editor"]


def editable_item(text="Testo originale", *, copies=1):
    from dataclasses import replace

    from labgale_labels.integration.contract import LabelLayout, LayoutElement

    return replace(
        item(),
        copies=copies,
        layout=LabelLayout(
            (
                LayoutElement(
                    type="text",
                    text=text,
                    x_mm=1.5,
                    y_mm=2,
                    width_mm=54,
                    height_mm=4,
                    font_size_pt=6,
                ),
            )
        ),
    )


def test_imported_single_label_starts_editable_and_text_undo_works():
    from types import SimpleNamespace

    with patch.object(ft.Control, "update"):
        job = LabelJob((editable_item(),), single_label=True)
        editor = LabelsEditor(MagicMock(), job=job)
        assert editor.editable_job and not editor.preview_mode
        element = editor.session.document.elements[0]
        assert not element.locked and not element.field
        editor.session.select(element.id)
        editor._refresh()
        assert not editor.properties.disabled
        field = editor._text_fields(element)[3]
        assert not field.disabled and field.value == "Testo originale"
        field.value = "Testo modificato"
        event = SimpleNamespace(control=field)
        field.on_change(event)
        field.on_blur(event)
        assert editor.session.document.elements[0].text == "Testo modificato"
        editor.session.undo()
        assert editor.session.document.elements[0].text == "Testo originale"
        editor.session.redo()
        assert editor.session.document.elements[0].text == "Testo modificato"
        editor._input_focus(event)
        editor._keyboard(SimpleNamespace(key="Backspace", ctrl=False, meta=False, shift=False))
        assert len(editor.session.document.elements) == 1
        assert job.items[0].layout.elements[0].text == "Testo originale"


def test_switching_variants_preserves_independent_edits_and_histories():
    from types import SimpleNamespace

    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(
            MagicMock(),
            job=LabelJob((editable_item("Prima"), editable_item("Seconda")), single_label=True),
        )
        element = editor.session.document.elements[0]
        editor.session.set_text(element.id, text="Prima modificata", field=None)
        editor._job_item_changed(SimpleNamespace(control=SimpleNamespace(value="1")))
        assert editor.session.document.elements[0].text == "Seconda"
        editor.session.set_text(element.id, text="Seconda modificata", field=None)
        editor._job_item_changed(SimpleNamespace(control=SimpleNamespace(value="0")))
        assert editor.session.document.elements[0].text == "Prima modificata"
        editor.session.undo()
        assert editor.session.document.elements[0].text == "Prima"
        editor._job_item_changed(SimpleNamespace(control=SimpleNamespace(value="1")))
        assert editor.session.document.elements[0].text == "Seconda modificata"


def test_export_uses_edited_variant_content_and_copies():
    import asyncio
    from io import BytesIO
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(
            MagicMock(),
            job=LabelJob(
                (editable_item("Originale prima", copies=2), editable_item("Originale seconda")),
                single_label=True,
            ),
        )
        element = editor.session.document.elements[0]
        editor.session.set_text(element.id, text="Prima corretta", field=None)
        editor._job_item_changed(SimpleNamespace(control=SimpleNamespace(value="1")))
        editor.session.set_text(element.id, text="Seconda corretta", field=None)
        save = AsyncMock(return_value="/chosen/job.pdf")
        with patch(
            "labgale_labels.ui.app.ft.FilePicker", return_value=SimpleNamespace(save_file=save)
        ):
            asyncio.run(editor._export_pdf(None))
        assert save.await_count == 1
        pdf = PdfReader(BytesIO(save.await_args.kwargs["src_bytes"]))
        assert len(pdf.pages) == 3
        assert [p.extract_text().strip() for p in pdf.pages] == [
            "Prima corretta",
            "Prima corretta",
            "Seconda corretta",
        ]


def test_working_text_not_saved_in_reusable_template_and_work_remains_edited(tmp_path):
    with patch.object(ft.Control, "update"):
        editor = LabelsEditor(
            MagicMock(),
            job=LabelJob((editable_item("Testo riservato originale"),), single_label=True),
        )
        editor.library_path = tmp_path
        e = editor.session.document.elements[0]
        editor.session.set_text(e.id, text="Testo riservato modificato", field=None)
        editor._save_library(None)
        paths = list(tmp_path.glob("*.json"))
        assert len(paths) == 1
        assert "riservato" not in paths[0].read_text()
        assert editor.session.document.elements[0].text == "Testo riservato modificato"
        assert "riservato" not in editor._reusable_document().to_json()


def test_replacement_template_materializes_values_for_content_editing():
    from labgale_labels.integration.editable_layout import materialize_document

    doc = job_template()
    values = {"job_intestazione": "Farmacia", "job_contenuto": "Testo effettivo", "job_parte": ""}
    working = materialize_document(doc, values)
    assert working.elements[1].text == "Testo effettivo"
    assert not working.elements[1].field and not working.elements[1].locked
    assert doc.elements[1].field == "job_contenuto"


def test_layout_contract_rejects_untrusted_resources_without_echo():
    job = LabelJob((editable_item(),), single_label=True)
    raw = json.loads(job.to_bytes())
    raw["items"][0]["layout"]["elements"][0]["url"] = "secret"
    with pytest.raises(ValueError, match="LabelJob non valido") as error:
        LabelJob.from_bytes(json.dumps(raw).encode())
    assert "secret" not in str(error.value)


def test_single_layout_cannot_be_silently_used_in_flow_or_mixed_variants():
    with pytest.raises(ValueError, match="coerenti"):
        LabelJob((editable_item(),))
    with pytest.raises(ValueError, match="coerenti"):
        LabelJob((editable_item(), item()), single_label=True)

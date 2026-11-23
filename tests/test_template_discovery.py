from unittest.mock import MagicMock, patch

import flet as ft
import pytest

from labgale_labels.core.editor import starter_document
from labgale_labels.templates.builtin import builtin_catalog, builtin_template, default_template
from labgale_labels.templates.catalog import discover_templates
from labgale_labels.templates.library import TemplateLibrary
from labgale_labels.ui.app import LabelsEditor


def write_model(path, name):
    doc = starter_document()
    doc.name = name
    path.write_text(doc.to_json(), encoding="utf-8")
    return doc


def test_builtin_new_files_appear_and_can_load_without_registration(tmp_path):
    with patch("labgale_labels.templates.builtin.builtin_directory", return_value=tmp_path):
        assert not builtin_catalog().entries
        write_model(tmp_path / "new-model.json", "Nuovo modello AI")
        assert [d.name for _, d in builtin_catalog().entries] == ["Nuovo modello AI"]
        assert builtin_template("new-model").name == "Nuovo modello AI"
        assert default_template().name == "Nuovo modello AI"
        (tmp_path / "new-model.json").unlink()
        assert not builtin_catalog().entries
        assert default_template().name == "Etichetta 70 × 40 mm"
        with pytest.raises(ValueError):
            builtin_template("new-model")


def test_discovery_uses_json_name_and_does_not_hide_duplicate_ids(tmp_path):
    first = write_model(tmp_path / "z.JSON", "Alfa")
    first.name = "Beta"
    (tmp_path / "a.json").write_text(first.to_json())
    (tmp_path / "notes.txt").write_text("not a template")
    (tmp_path / "folder.json").mkdir()
    scan = discover_templates(tmp_path)
    assert [d.name for _, d in scan.entries] == ["Alfa", "Beta"]
    assert scan.entries[0][1].template_id == scan.entries[1][1].template_id
    assert not scan.errors


@pytest.mark.parametrize("source", ["bad json", "[]", "null", "42", '{"elements":[null]}'])
def test_bad_files_reported_without_hiding_valid_models(tmp_path, source):
    write_model(tmp_path / "ok.json", "Valido")
    (tmp_path / "broken.json").write_text(source)
    scan = discover_templates(tmp_path)
    assert len(scan.entries) == 1
    assert len(scan.errors) == 1
    assert "broken.json" in scan.errors[0]


def test_bom_supported_and_oversized_file_is_reported(tmp_path):
    doc = starter_document()
    (tmp_path / "bom.json").write_text(doc.to_json(), encoding="utf-8-sig")
    (tmp_path / "large.json").write_bytes(b" " * 2_000_001)
    scan = discover_templates(tmp_path)
    assert len(scan.entries) == 1
    assert "massimo 2 MB" in scan.errors[0]


def test_builtin_loader_does_not_resolve_outside_directory(tmp_path):
    root = tmp_path / "builtins"
    root.mkdir()
    write_model(tmp_path / "outside.json", "Outside")
    with (
        patch("labgale_labels.templates.builtin.builtin_directory", return_value=root),
        pytest.raises(ValueError),
    ):
        builtin_template("../outside")


def test_discovery_supports_packaged_resources(tmp_path):
    import zipfile

    archive = tmp_path / "templates.zip"
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("builtins/new.json", starter_document().to_json())
    with zipfile.ZipFile(archive) as source:
        root = zipfile.Path(source, at="builtins/")
        assert len(discover_templates(root).entries) == 1
        with patch("labgale_labels.templates.builtin.builtin_directory", return_value=root):
            assert builtin_template("new").name == "Etichetta 70 × 40 mm"


def test_personal_library_scans_uppercase_json_and_reports_bad_file(tmp_path):
    write_model(tmp_path / "custom.JSON", "Modello personale")
    (tmp_path / "bad.json").write_text("bad")
    library = TemplateLibrary(tmp_path)
    assert len(library.entries()) == 1
    assert library.scan().errors
    library.rename(tmp_path / "custom.JSON", "Rinominato")
    assert library.entries()[0][1].name == "Rinominato"


def test_ui_refresh_and_search_discover_without_restart(tmp_path):
    with patch.object(ft.Control, "update"):
        ui = LabelsEditor(MagicMock())
        ui.library_path = tmp_path
        doc = write_model(tmp_path / "my-ai.json", "Personalizzato AI")
        ui.model_search.value = "Personalizzato AI"
        ui._refresh_library()
        assert ui.library.controls[-1].value == "1 risultati"
        ui._load_personal(tmp_path / "my-ai.json")
        assert ui.session.document.name == doc.name
        assert ui.active_template_path == tmp_path / "my-ai.json"
        (tmp_path / "my-ai.json").unlink()
        ui._refresh_library()
        assert ui.library.controls[-1].value == "0 risultati"


def test_model_picker_closes_after_successful_load():
    with patch.object(ft.Control, "update"):
        ui = LabelsEditor(MagicMock())
        ui._model_picker_open = True
        ui._dialog_open = True
        ui._load_library_document(starter_document)
        ui.page.pop_dialog.assert_called_once()
        assert not ui._model_picker_open
        assert not ui._dialog_open

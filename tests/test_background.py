import base64
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from PIL import Image
from pypdf import PdfReader

from labgale_labels.core.background import LabelBackground, background_bytes, read_background_image
from labgale_labels.core.document import LabelDocument
from labgale_labels.core.editor import EditorSession, starter_document
from labgale_labels.core.interaction import hit_test
from labgale_labels.printing.pdf_service import PdfService
from labgale_labels.printing.profile import PrintProfile
from labgale_labels.ui.app import LabelsEditor


def make_background(**kwargs):
    image = Image.new("RGB", (100, 50), "red")
    output = BytesIO()
    image.save(output, format="PNG")
    return LabelBackground(image_base64=base64.b64encode(output.getvalue()).decode(), **kwargs)


def test_old_documents_load_without_background():
    data = starter_document().to_json_dict()
    data.pop("background", None)
    assert LabelDocument.from_json_dict(data).background is None


def test_background_roundtrip_and_undo_removal():
    session = EditorSession(starter_document())
    original = session.document.to_json()
    background = make_background(fit="contain", opacity=0.4)
    session._edit(lambda: setattr(session.document, "background", background))
    assert LabelDocument.from_json(session.document.to_json()).background == background
    session._edit(lambda: setattr(session.document, "background", None))
    session.undo()
    assert session.document.background == background
    session.undo()
    assert session.document.to_json() == original
    session.redo()
    assert session.document.background == background


@pytest.mark.parametrize("fit", ["cover", "contain", "stretch"])
def test_background_shared_raster_fit(fit):
    raw = background_bytes(make_background(fit=fit), 40, 40)
    with Image.open(BytesIO(raw)) as image:
        assert image.size == (472, 472)
        assert image.getpixel((image.width // 2, image.height // 2)) == (255, 0, 0)
        assert image.getpixel((image.width // 2, 0)) == (
            (255, 255, 255) if fit == "contain" else (255, 0, 0)
        )


def test_opacity_is_composited_consistently_on_white():
    with Image.open(BytesIO(background_bytes(make_background(opacity=0.5), 57, 31))) as image:
        pixel = image.getpixel((100, 100))
        assert pixel == (255, 127, 127)
    with Image.open(BytesIO(background_bytes(make_background(opacity=0), 57, 31))) as image:
        assert image.getpixel((100, 100)) == (255, 255, 255)


@pytest.mark.parametrize(
    "change", [{"fit": "invalid"}, {"opacity": 1.1}, {"opacity": -1}, {"opacity": float("nan")}]
)
def test_invalid_background_options_are_rejected(change):
    with pytest.raises(ValueError):
        LabelBackground.model_validate({**make_background().model_dump(), **change})


def test_bad_image_rejected_before_pdf_is_created(tmp_path):
    doc = starter_document()
    doc.background = LabelBackground(image_base64="not_base64")
    path = tmp_path / "invalid.pdf"
    with pytest.raises(ValueError, match="sfondo"):
        PdfService().generate(doc, {}, str(path))
    assert not path.exists()


def test_png_and_jpeg_allowed_but_other_formats_rejected():
    output = BytesIO()
    Image.new("RGB", (20, 20), "blue").save(output, format="JPEG")
    assert read_background_image(output.getvalue()).size == (20, 20)
    output = BytesIO()
    Image.new("RGB", (20, 20), "blue").save(output, format="GIF")
    with pytest.raises(ValueError, match="PNG o JPEG"):
        read_background_image(output.getvalue())


@pytest.mark.parametrize("media,copies", [("label", 1), ("a4", 30)])
def test_pdf_background_present_on_every_sheet_and_size_correct(tmp_path, media, copies):
    doc = starter_document()
    doc.elements.clear()
    doc.background = make_background()
    path = tmp_path / f"{media}.pdf"
    PdfService().generate(doc, {}, str(path), profile=PrintProfile(media=media, copies=copies))
    reader = PdfReader(path)
    assert all(page.images for page in reader.pages)
    assert float(reader.pages[0].mediabox.width) == pytest.approx(
        (210 if media == "a4" else 70) * 72 / 25.4, abs=0.01
    )
    assert len(reader.pages) == (3 if media == "a4" else 1)


def test_background_offset_cannot_clip_full_label(tmp_path):
    doc = starter_document()
    doc.elements.clear()
    doc.background = make_background()
    with pytest.raises(ValueError, match="Offset"):
        PdfService().generate(
            doc, {}, str(tmp_path / "offset.pdf"), profile=PrintProfile(offset_x_mm=1)
        )


def test_background_is_not_an_element_and_does_not_intercept_clicks():
    with patch.object(ft.Control, "update"):
        ui = LabelsEditor(MagicMock())
        ui.session.document.background = make_background()
        ui._refresh()
        background = ui.canvas.controls[1]
        assert isinstance(background, ft.Container)
        assert background.ignore_interactions
        assert len(ui.session.document.elements) == 16
        assert hit_test(ui.session.document, 30, 100, ui.scale) == "composition"
        ui.canvas_input.on_tap_down(SimpleNamespace(local_position=SimpleNamespace(x=30, y=100)))
        assert ui.session.selected_id == "composition"
        ui._set_background_property("fit", "contain")
        assert ui.session.document.background.fit == "contain"
        ui._set_background_opacity(SimpleNamespace(control=SimpleNamespace(value="35")))
        assert ui.session.document.background.opacity == 0.35


def test_background_upload_uses_real_png_and_can_be_undone():
    import asyncio
    from unittest.mock import AsyncMock

    raw = base64.b64decode(make_background().image_base64)
    with patch.object(ft.Control, "update"), patch.object(ft, "FilePicker") as picker:
        picker.return_value.pick_files = AsyncMock(return_value=[SimpleNamespace(bytes=raw)])
        ui = LabelsEditor(MagicMock())
        asyncio.run(ui._load_background(None))
        assert ui.session.document.background is not None
        assert ui.session.document.background.image_base64 == base64.b64encode(raw).decode()
        assert ui.session.undo()
        assert ui.session.document.background is None

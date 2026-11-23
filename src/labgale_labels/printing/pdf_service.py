from math import floor

from reportlab.pdfgen import canvas

from ..core.data_validation import validate_label_data
from ..core.document import LabelDocument
from ..core.render_validation import validate_rendered_text
from ..core.renderer import PdfLabelRenderer
from ..core.units import mm_to_pt
from ..core.validation import validate_document
from .profile import PrintProfile


class PdfService:
    def __init__(self):
        self.renderer = PdfLabelRenderer()

    def generate(
        self,
        document: LabelDocument,
        data: dict,
        output_path: str,
        *,
        profile: PrintProfile | None = None,
        operational=False,
    ) -> str:
        issues = validate_document(document) + validate_rendered_text(document, data)
        if operational:
            issues += validate_label_data(document, data)
        errors = [item for item in issues if item.severity == "error"]
        if errors:
            raise ValueError("; ".join(item.message for item in errors))
        if profile is None:
            profile = document.print_profile
        w, h = document.dimensions.width_mm, document.dimensions.height_mm
        pw, ph = (210, 297) if profile.media == "a4" else (w, h)
        margin = profile.margin_mm if profile.media == "a4" else 0
        cols = floor((pw - 2 * margin + profile.gap_x_mm) / (w + profile.gap_x_mm))
        rows = floor((ph - 2 * margin + profile.gap_y_mm) / (h + profile.gap_y_mm))
        if cols < 1 or rows < 1:
            raise ValueError("L'etichetta non entra nel supporto selezionato")
        positions = []
        for index in range(profile.copies):
            slot = index % (cols * rows)
            x = margin + (slot % cols) * (w + profile.gap_x_mm) + profile.offset_x_mm
            y = margin + (slot // cols) * (h + profile.gap_y_mm) + profile.offset_y_mm
            background_outside = bool(
                document.background
                and document.background.visible
                and (x < 0 or y < 0 or x + w > pw or y + h > ph)
            )
            if background_outside or any(
                e.visible
                and (
                    x + e.position.x_mm < 0
                    or y + e.position.y_mm < 0
                    or x + e.position.x_mm + e.size.width_mm > pw
                    or y + e.position.y_mm + e.size.height_mm > ph
                )
                for e in document.elements
            ):
                raise ValueError("Offset di calibrazione porta il contenuto fuori dal supporto")
            positions.append((index, x, y))
        pdf = canvas.Canvas(output_path, pagesize=(mm_to_pt(pw), mm_to_pt(ph)))
        for index, x, y in positions:
            if index and index % (cols * rows) == 0:
                pdf.showPage()
            pdf.saveState()
            pdf.translate(mm_to_pt(x), mm_to_pt(ph - y - h))
            self.renderer.draw_label(pdf, document, data)
            pdf.restoreState()
        pdf.showPage()
        pdf.save()
        return output_path

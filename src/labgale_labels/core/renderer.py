"""PDF renderer at true physical dimensions, with clipping and line wrapping."""

from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas

from .background import background_bytes
from .document import LabelDocument
from .elements import GraphicElement, ShapeElement, TextElement
from .text_bindings import resolve_text
from .text_layout import font_name, text_lines
from .units import mm_to_pt


class PdfLabelRenderer:
    def render(self, document: LabelDocument, data: dict, output_path: str) -> str:
        page_w = mm_to_pt(document.dimensions.width_mm)
        page_h = mm_to_pt(document.dimensions.height_mm)
        pdf = canvas.Canvas(output_path, pagesize=(page_w, page_h))

        self.draw_label(pdf, document, data)
        pdf.showPage()
        pdf.save()
        return output_path

    def draw_label(self, pdf, document, data):
        page_h = mm_to_pt(document.dimensions.height_mm)
        if document.background and document.background.visible:
            from io import BytesIO

            from reportlab.lib.utils import ImageReader

            raw = background_bytes(
                document.background, document.dimensions.width_mm, document.dimensions.height_mm
            )
            pdf.drawImage(
                ImageReader(BytesIO(raw)), 0, 0, mm_to_pt(document.dimensions.width_mm), page_h
            )
        for element in document.elements:
            if not element.visible:
                continue
            x = mm_to_pt(element.position.x_mm)
            top = page_h - mm_to_pt(element.position.y_mm)
            w = mm_to_pt(element.size.width_mm)
            h = mm_to_pt(element.size.height_mm)
            bottom = top - h

            if isinstance(element, TextElement):
                value = resolve_text(element.text or "", data)
                if element.field:
                    raw = data.get(element.field)
                    value = "" if raw is None else str(raw)
                style = element.style
                font = font_name(style)
                font_size = style.font_size_pt
                leading = 1.2 * font_size
                pdf.saveState()
                clip_path = pdf.beginPath()
                clip_path.rect(x, bottom, w, h)
                pdf.clipPath(clip_path, stroke=0, fill=0)
                pdf.setFont(font, font_size)
                pdf.setFillColor(HexColor(style.color))
                baseline = top - font_size
                for line in text_lines(value, element):
                    text_width = pdf.stringWidth(line, font, font_size)
                    text_x = x + (
                        (w - text_width) / 2
                        if style.alignment == "center"
                        else (w - text_width if style.alignment == "right" else 0)
                    )
                    pdf.drawString(text_x, baseline, line)
                    baseline -= leading
                pdf.restoreState()
            elif isinstance(element, GraphicElement):
                from io import BytesIO

                from reportlab.graphics import renderPDF
                from reportlab.graphics.barcode import createBarcodeDrawing
                from reportlab.lib.utils import ImageReader

                from .graphics import graphic_bytes

                if element.type == "barcode":
                    value = resolve_text(element.value, data)
                    graphic_bytes(element, data)  # Validate using the same rules as preview.
                    drawing = createBarcodeDrawing("Code128", value=value, humanReadable=True)
                    pdf.saveState()
                    pdf.translate(x, bottom)
                    pdf.scale(w / drawing.width, h / drawing.height)
                    renderPDF.draw(drawing, pdf, 0, 0)
                    pdf.restoreState()
                else:
                    raw = graphic_bytes(element, data)
                    pdf.drawImage(
                        ImageReader(BytesIO(raw)),
                        x,
                        bottom,
                        w,
                        h,
                        preserveAspectRatio=True,
                        anchor="c",
                        mask="auto",
                    )
            elif isinstance(element, ShapeElement):
                pdf.saveState()
                pdf.setStrokeColor(HexColor(element.stroke_color))
                pdf.setLineWidth(element.stroke_width_pt)
                if element.type == "line":
                    pdf.line(x, bottom + h / 2, x + w, bottom + h / 2)
                else:
                    if element.fill_color:
                        pdf.setFillColor(HexColor(element.fill_color))
                    pdf.rect(x, bottom, w, h, stroke=1, fill=1 if element.fill_color else 0)
                pdf.restoreState()

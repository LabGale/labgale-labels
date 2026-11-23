"""One text layout implementation for validation and PDF rendering."""

from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth

from .units import mm_to_pt


def font_name(style):
    if style.font_family == "Times-Roman":
        return (
            "Times-BoldItalic"
            if style.bold and style.italic
            else (
                "Times-Bold" if style.bold else ("Times-Italic" if style.italic else "Times-Roman")
            )
        )
    base = style.font_family
    return base + (
        "-BoldOblique"
        if style.bold and style.italic
        else ("-Bold" if style.bold else ("-Oblique" if style.italic else ""))
    )


def text_lines(value, element):
    return [
        line
        for part in value.split("\n")
        for line in (
            [part]
            if stringWidth(part, font_name(element.style), element.style.font_size_pt)
            <= mm_to_pt(element.size.width_mm) + 0.001
            else simpleSplit(
                part,
                font_name(element.style),
                element.style.font_size_pt,
                mm_to_pt(element.size.width_mm),
            )
            or [""]
        )
    ]

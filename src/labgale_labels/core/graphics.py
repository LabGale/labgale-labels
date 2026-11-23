"""Embedded raster images and codes; never loads URLs or arbitrary file paths."""

import base64
from io import BytesIO

import qrcode
from PIL import Image
from qrcode.exceptions import DataOverflowError
from reportlab.graphics.barcode import createBarcodeDrawing

from .text_bindings import resolve_text


def graphic_bytes(element, data):
    if element.type == "image":
        try:
            raw = base64.b64decode(element.image_base64, validate=True)
            with Image.open(BytesIO(raw)) as image:
                if image.width * image.height > 16000000:
                    raise ValueError("Immagine troppo grande")
                image.verify()
            return raw
        except Exception as exc:
            raise ValueError("Immagine incorporata non valida") from exc
    value = resolve_text(element.value, data)
    if not value.strip():
        raise ValueError("Contenuto codice mancante")
    if element.type == "qr":
        output = BytesIO()
        try:
            qrcode.make(value).save(output, format="PNG")
        except DataOverflowError as exc:
            raise ValueError("Contenuto troppo lungo per il codice QR") from exc
        return output.getvalue()
    if not value.isascii() or any(ord(c) < 32 for c in value):
        raise ValueError("Code128 richiede testo ASCII stampabile")
    drawing = createBarcodeDrawing("Code128", value=value, barHeight=60, humanReadable=True)
    # ReportLab's SVG is supported by Flet without a platform raster backend.
    return drawing.asString("svg").encode("utf-8")

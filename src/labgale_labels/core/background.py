"""Portable label backgrounds, shared raster preparation for editor and PDF."""

import base64
from functools import lru_cache
from io import BytesIO
from math import sqrt
from typing import Literal

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field


class LabelBackground(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    image_base64: str = Field(max_length=2_000_000)
    fit: Literal["cover", "contain", "stretch"] = "cover"
    opacity: float = Field(default=1, ge=0, le=1)
    visible: bool = True


def read_background_image(raw):
    try:
        with Image.open(BytesIO(raw)) as source:
            if source.format not in {"PNG", "JPEG"}:
                raise ValueError("Usa un'immagine PNG o JPEG")
            if source.width * source.height > 16_000_000:
                raise ValueError("Sfondo troppo grande: massimo 16 megapixel")
            source.load()
            return ImageOps.exif_transpose(source).convert("RGBA")
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Immagine di sfondo non valida") from exc


def background_bytes(background, width_mm, height_mm):
    return _prepare_background(
        background.image_base64, background.fit, background.opacity, width_mm, height_mm
    )


@lru_cache(maxsize=4)
def _prepare_background(encoded, fit, opacity, width_mm, height_mm):
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("Base64 dello sfondo non valido") from exc
    image = read_background_image(raw)
    # 300 dpi at the physical label size, capped at 16 megapixels for large pages.
    width, height = max(1, round(width_mm * 300 / 25.4)), max(1, round(height_mm * 300 / 25.4))
    if width * height > 16_000_000:
        factor = sqrt(16_000_000 / (width * height))
        width, height = max(1, int(width * factor)), max(1, int(height * factor))
    size = (width, height)
    if fit == "cover":
        image = ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)
    elif fit == "contain":
        image = ImageOps.contain(image, size, method=Image.Resampling.LANCZOS)
    else:
        image = image.resize(size, Image.Resampling.LANCZOS)
    result = Image.new("RGBA", size, "white")
    result.alpha_composite(image, ((width - image.width) // 2, (height - image.height) // 2))
    result = Image.blend(Image.new("RGB", size, "white"), result.convert("RGB"), opacity)
    stream = BytesIO()
    result.save(stream, format="PNG")
    return stream.getvalue()

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Position(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    x_mm: float = 0
    y_mm: float = 0


class Size(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    width_mm: float = Field(gt=0)
    height_mm: float = Field(gt=0)


class TextStyle(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    font_family: Literal["Helvetica", "Times-Roman", "Courier"] = "Helvetica"
    color: str = Field(default="#000000", pattern=r"^#[0-9a-fA-F]{6}$")
    font_size_pt: float = Field(default=8, gt=0)
    bold: bool = False
    italic: bool = False
    alignment: Literal["left", "center", "right"] = "left"


class LabelElement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str = ""
    group_id: str | None = None
    type: str
    position: Position
    size: Size
    visible: bool = True
    locked: bool = False


class TextElement(LabelElement):
    type: Literal["text"] = "text"
    text: str | None = None
    field: str | None = None
    style: TextStyle = Field(default_factory=TextStyle)


class ShapeElement(LabelElement):
    type: Literal["rectangle", "line"] = "rectangle"
    stroke_width_pt: float = Field(default=0.5, gt=0, allow_inf_nan=False)
    stroke_color: str = Field(default="#222222", pattern=r"^#[0-9a-fA-F]{6}$")
    fill_color: str | None = None


class GraphicElement(LabelElement):
    type: Literal["image", "qr", "barcode"]
    image_base64: str = Field(default="", max_length=2000000)
    value: str = Field(default="", max_length=2000)


def element_from_dict(data: dict[str, Any]) -> LabelElement:
    element_type = data.get("type")
    if element_type == "text":
        return TextElement.model_validate(data)
    if element_type in {"image", "qr", "barcode"}:
        return GraphicElement.model_validate(data)
    if element_type in {"rectangle", "line"}:
        return ShapeElement.model_validate(data)
    raise ValueError(f"Tipo di elemento non supportato: {element_type}")

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .background import LabelBackground
from .elements import GraphicElement, ShapeElement, TextElement, element_from_dict
from .print_profile import PrintProfile


class Dimensions(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    width_mm: float = Field(gt=0, le=500)
    height_mm: float = Field(gt=0, le=500)
    orientation: Literal["landscape", "portrait"] = "landscape"


class LabelDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    template_id: str
    name: str
    description: str = ""
    created_at: datetime | None = None
    modified_at: datetime | None = None
    print_profile: PrintProfile = Field(default_factory=PrintProfile)
    safety_margin_mm: float = Field(default=0, ge=0, allow_inf_nan=False)
    background: LabelBackground | None = None
    category: str = "generic"
    dimensions: Dimensions
    elements: list[TextElement | ShapeElement | GraphicElement] = Field(
        default_factory=list, max_length=500
    )

    @classmethod
    def from_json_dict(cls, data: dict[str, Any]) -> LabelDocument:
        raw = dict(data)
        raw["elements"] = [element_from_dict(item) for item in raw.get("elements", [])]
        return cls.model_validate(raw)

    @classmethod
    def from_json(cls, source: str) -> LabelDocument:
        import json

        return cls.from_json_dict(json.loads(source))

    def to_json_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def to_json(self, *, indent: int = 2) -> str:
        import json

        return json.dumps(self.to_json_dict(), ensure_ascii=False, indent=indent)

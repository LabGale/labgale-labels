from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PrintProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    media: Literal["label", "a4"] = "label"
    copies: int = Field(default=1, ge=1, le=500)
    margin_mm: float = Field(default=5, ge=0)
    gap_x_mm: float = Field(default=2, ge=0)
    gap_y_mm: float = Field(default=2, ge=0)
    offset_x_mm: float = 0
    offset_y_mm: float = 0

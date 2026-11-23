from typing import Protocol

from ..core.document import LabelDocument


class LabelRenderer(Protocol):
    """Future ZPL backends must implement this contract explicitly."""

    def render(self, document: LabelDocument, data: dict, output_path: str) -> str: ...

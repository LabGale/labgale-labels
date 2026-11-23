"""Safe value substitution for static text elements with {{field}} tokens."""

from __future__ import annotations

import re
from collections.abc import Mapping

TOKENS = re.compile(r"\{\{([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)\}\}")


def resolve_text(text: str, data: Mapping[str, object]) -> str:
    """Replace only simple named tokens. No Python expression evaluation."""
    return TOKENS.sub(lambda m: "" if data.get(m.group(1)) is None else str(data[m.group(1)]), text)


def preview_text(text: str, field_registry: Mapping) -> str:
    """Render semantic placeholders in the canvas without private patient data."""
    return TOKENS.sub(
        lambda m: (
            f"«{field_registry[m.group(1)].label if m.group(1) in field_registry else m.group(1)}»"
        ),
        text,
    )

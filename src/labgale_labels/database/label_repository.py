"""Only Labels-owned collections can be written here."""

from typing import Any


class LabelRepository:
    TEMPLATES = "labelTemplates"
    PROFILES = "labelProfiles"
    PRINT_HISTORY = "labelPrintHistory"
    ASSETS = "labelAssets"

    def __init__(self, database: Any, farmacia_id: str):
        if not isinstance(farmacia_id, str) or not farmacia_id.strip():
            raise ValueError("farmaciaId deve essere una stringa non vuota")
        self.db = database
        self.farmacia_id = farmacia_id

    def save_template(self, document: dict) -> None:
        if not isinstance(document, dict) or not document.get("template_id"):
            raise ValueError("template_id obbligatorio")
        if "farmaciaId" in document and document["farmaciaId"] != self.farmacia_id:
            raise ValueError("farmaciaId non corrispondente")
        stored = {**document, "farmaciaId": self.farmacia_id}
        self.db[self.TEMPLATES].replace_one(
            {"template_id": stored["template_id"], "farmaciaId": self.farmacia_id},
            stored,
            upsert=True,
        )

    def list_templates(self) -> list[dict]:
        return list(self.db[self.TEMPLATES].find({"farmaciaId": self.farmacia_id}))

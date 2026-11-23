"""Read-only, pharmacy-scoped access to operational LabGale records."""

from typing import Any

from bson import ObjectId
from bson.errors import InvalidId

from ..core.label_data import LabelData


class LabGaleReadAdapter:
    def __init__(self, database: Any, farmacia_id: str, *, pharmacy: dict | None = None):
        if not isinstance(farmacia_id, str) or not farmacia_id.strip():
            raise ValueError("farmaciaId deve essere una stringa non vuota")
        self.db = database
        self.farmacia_id = farmacia_id
        self.pharmacy = dict(pharmacy or {})

    def list_work_orders(self, limit: int = 100) -> list[dict]:
        if not 1 <= limit <= 500:
            raise ValueError("limit deve essere compreso tra 1 e 500")
        cursor = self.db["foglioLavorazione"].find({"farmaciaId": self.farmacia_id})
        return list(cursor.sort("_id", -1).limit(limit))

    def get_work_order(self, numero_progressivo: str) -> dict | None:
        if not isinstance(numero_progressivo, str) or not numero_progressivo.strip():
            raise ValueError("numeroProgressivo non valido")
        return self.db["foglioLavorazione"].find_one(
            {
                "farmaciaId": self.farmacia_id,
                "numeroProgressivo": numero_progressivo,
            }
        )

    def get_procedure(self, work_order: dict) -> dict | None:
        source_id = work_order.get("proceduraId")
        if isinstance(source_id, ObjectId):
            object_id = source_id
        else:
            try:
                object_id = ObjectId(source_id) if isinstance(source_id, str) else None
            except InvalidId, TypeError:
                object_id = None
        if object_id is not None:
            found = self.db["procedure"].find_one(
                {"_id": object_id, "farmaciaId": self.farmacia_id}
            )
            if found is not None:
                return found
        code = work_order.get("proceduraCodice")
        if isinstance(code, str) and code.strip():
            return self.db["procedure"].find_one({"codice": code, "farmaciaId": self.farmacia_id})
        return None

    def get_label_data(self, numero_progressivo: str) -> LabelData | None:
        work_order = self.get_work_order(numero_progressivo)
        if work_order is None:
            return None
        procedure = dict(self.get_procedure(work_order) or {})
        procedure.update(
            {
                f"farmacia_{key}": value
                for key, value in self.pharmacy.items()
                if key in {"nome", "indirizzo", "telefono"}
            }
        )
        return LabelData.from_documents(work_order, procedure)

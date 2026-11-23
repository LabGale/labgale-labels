import pytest
from bson import ObjectId

from labgale_labels.config import Settings
from labgale_labels.database.connection import MongoConnection
from labgale_labels.database.label_repository import LabelRepository
from labgale_labels.database.labgale_adapter import LabGaleReadAdapter


class Collection:
    def __init__(self, documents=()):
        self.documents = list(documents)
        self.writes = []

    def find_one(self, query):
        return next(
            (d for d in self.documents if all(d.get(k) == v for k, v in query.items())), None
        )

    def find(self, query):
        return Cursor([d for d in self.documents if all(d.get(k) == v for k, v in query.items())])

    def replace_one(self, query, document, upsert=False):
        self.writes.append((query, document, upsert))


class Cursor:
    def __init__(self, documents):
        self.documents = documents

    def sort(self, key, direction):
        self.documents.sort(key=lambda d: str(d.get(key, "")), reverse=direction == -1)
        return self

    def limit(self, number):
        self.documents = self.documents[:number]
        return self

    def __iter__(self):
        return iter(self.documents)


def test_pharmacy_isolation_and_procedure_lookup():
    oid = ObjectId()
    db = {
        "foglioLavorazione": Collection(
            [
                {
                    "farmaciaId": "A",
                    "numeroProgressivo": "370-2026",
                    "proceduraId": str(oid),
                    "dataPreparazione": "2026-11-10",
                    "scadenza": "2027-05-09",
                    "numeroUnita": 30,
                    "unitaMisura": "g",
                    "datiRicetta": {"paziente": "Riservato"},
                },
                {"farmaciaId": "B", "numeroProgressivo": "999-2026"},
            ]
        ),
        "procedure": Collection(
            [
                {"_id": oid, "farmaciaId": "B", "titolo": "Non accessibile"},
                {"_id": oid, "farmaciaId": "A", "titolo": "Preparazione A"},
            ]
        ),
    }
    adapter = LabGaleReadAdapter(db, "A")
    assert adapter.get_work_order("999-2026") is None
    assert len(adapter.list_work_orders()) == 1
    data = adapter.get_label_data("370-2026")
    assert data.get("nome_preparazione") == "Preparazione A"
    assert data.get("data_scadenza") == "2027-05-09"
    assert data.get("quantita") == "30 g"
    assert data.get("paziente") == "Riservato"
    assert db["foglioLavorazione"].writes == []
    assert db["procedure"].writes == []


def test_fallback_code_scoped_and_invalid_id():
    db = {
        "foglioLavorazione": Collection(),
        "procedure": Collection(
            [
                {"farmaciaId": "B", "codice": "PRO-0035", "titolo": "Other"},
                {"farmaciaId": "A", "codice": "PRO-0035", "titolo": "Correct"},
            ]
        ),
    }
    adapter = LabGaleReadAdapter(db, "A")
    assert (
        adapter.get_procedure({"proceduraId": "bad", "proceduraCodice": "PRO-0035"})["titolo"]
        == "Correct"
    )


def test_repository_rejects_other_pharmacy():
    db = {"labelTemplates": Collection()}
    repo = LabelRepository(db, "A")
    with pytest.raises(ValueError):
        repo.save_template({"template_id": "x", "farmaciaId": "B"})
    assert not db["labelTemplates"].writes
    repo.save_template({"template_id": "x"})
    assert db["labelTemplates"].writes[0][1]["farmaciaId"] == "A"


def test_injected_client_is_not_closed():
    db = object()
    connection = MongoConnection(Settings(), lambda: {"Laboratorio": db})
    assert connection.database() is db
    connection.close()
    assert connection.database() is db

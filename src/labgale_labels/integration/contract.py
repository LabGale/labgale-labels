"""Shared wire contract. No GUI, database, credentials or executable paths."""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

MAX_BYTES = 4 * 1024 * 1024
PROTOCOL_VERSION = 1
SUPPORTED_PROTOCOL_VERSIONS = frozenset({PROTOCOL_VERSION})
VALUE_KEYS = frozenset(
    [
        "farmacia_nome",
        "farmacia_ragione_sociale",
        "farmacia_indirizzo",
        "farmacia_telefono",
        "farmacia_partita_iva",
        "nome_preparazione",
        "titolo_monografia",
        "numero_lotto",
        "lotto_effettivo",
        "data_preparazione",
        "data_scadenza",
        "paziente",
        "medico",
        "specie_animale",
        "via_veterinaria",
        "composizione_etichetta",
        "composizione_base",
        "posologia",
        "modalita_uso",
        "forma_farmaceutica",
        "contenuto",
        "conservazione",
        "avvertenze",
        "flag_speciali",
        "tipo_ricetta",
        "prezzo_visualizzato",
    ]
)


@dataclass(frozen=True)
class LayoutElement:
    """Resolved native layout, with no executable content or external resources."""

    type: str
    x_mm: float
    y_mm: float
    width_mm: float
    height_mm: float
    text: str = ""
    font_size_pt: float = 6.0
    bold: bool = False
    italic: bool = False
    alignment: str = "left"
    stroke_width_pt: float = 0.3
    role: str = "body"

    def __post_init__(self):
        if self.type not in {"text", "line"} or self.alignment not in {"left", "center", "right"}:
            raise ValueError("Elemento di impaginazione non valido")
        if self.role not in {"body", "footer"}:
            raise ValueError("Ruolo del contenuto non valido")
        numbers = (
            self.x_mm,
            self.y_mm,
            self.width_mm,
            self.height_mm,
            self.font_size_pt,
            self.stroke_width_pt,
        )
        if any(type(v) not in (float, int) or not math.isfinite(v) for v in numbers):
            raise ValueError("Geometria non valida")
        if (
            max(abs(self.x_mm), abs(self.y_mm)) > 1000
            or not 0 < self.width_mm <= 500
            or not 0 < self.height_mm <= 500
            or not 1 <= self.font_size_pt <= 100
            or not 0 < self.stroke_width_pt <= 10
        ):
            raise ValueError("Dimensioni di impaginazione non valide")
        if type(self.bold) is not bool or type(self.italic) is not bool:
            raise ValueError("Stile non valido")
        if (
            not isinstance(self.text, str)
            or len(self.text) > 50000
            or any(ord(c) < 32 and c not in "\n\t" for c in self.text)
        ):
            raise ValueError("Testo di impaginazione non valido")


@dataclass(frozen=True)
class LabelLayout:
    elements: tuple[LayoutElement, ...]
    width_mm: float = 57
    height_mm: float = 31
    needs_review: bool = False

    def __post_init__(self):
        if (
            type(self.width_mm) not in (float, int)
            or self.width_mm != 57
            or type(self.height_mm) not in (float, int)
            or self.height_mm != 31
            or type(self.needs_review) is not bool
            or not isinstance(self.elements, tuple)
            or not 1 <= len(self.elements) <= 500
            or any(not isinstance(e, LayoutElement) for e in self.elements)
        ):
            raise ValueError("Layout etichetta non valido")


@dataclass(frozen=True)
class LabelItem:
    values: dict[str, str]
    category: str = "magistrale"
    copies: int = 1
    layout: LabelLayout | None = None

    def __post_init__(self):
        if self.layout is not None and not isinstance(self.layout, LabelLayout):
            raise ValueError("Layout ricevuto non valido")
        if self.category not in {"magistrale", "officinale"}:
            raise ValueError("Tipo di preparazione non supportato")
        if type(self.copies) is not int or not 1 <= self.copies <= 500:
            raise ValueError("Numero copie non valido (1–500)")
        if not isinstance(self.values, dict) or self.values.keys() - VALUE_KEYS:
            raise ValueError("Campi del lavoro non riconosciuti")
        if any(
            not isinstance(v, str)
            or len(v) > 50000
            or any(ord(c) < 32 and c not in "\n\t" for c in v)
            for v in self.values.values()
        ):
            raise ValueError("Valori del lavoro non validi")
        required = {
            "farmacia_nome",
            "farmacia_indirizzo",
            "farmacia_telefono",
            "nome_preparazione",
            "numero_lotto",
            "data_preparazione",
            "data_scadenza",
            "composizione_etichetta",
            "contenuto",
            "posologia",
            "modalita_uso",
            "prezzo_visualizzato",
            "avvertenze",
        }
        required.add("medico" if self.category == "magistrale" else "lotto_effettivo")
        if any(not self.values.get(k, "").strip() for k in required):
            raise ValueError("Lavoro incompleto: mancano dati obbligatori")

        try:
            prepared = datetime.strptime(self.values["data_preparazione"], "%d/%m/%y")
            expiry = datetime.strptime(self.values["data_scadenza"], "%d/%m/%y")
        except ValueError:
            raise ValueError("Date del lavoro non valide") from None
        if expiry < prepared:
            raise ValueError("Scadenza precedente alla preparazione")
        if "portata dei bambini" not in self.values["avvertenze"].lower():
            raise ValueError("Avvertenza bambini assente")


@dataclass(frozen=True)
class LabelJob:
    """Job wire format; schema_version is independent of either app's release version."""

    items: tuple[LabelItem, ...]
    schema_version: int = PROTOCOL_VERSION
    job_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: float = field(default_factory=time.time)
    expires_at: float = field(default_factory=lambda: time.time() + 300)
    single_label: bool = False
    template_id: str | None = None

    def __post_init__(self):
        if (
            type(self.schema_version) is not int
            or self.schema_version not in SUPPORTED_PROTOCOL_VERSIONS
        ):
            raise ValueError("Versione del protocollo LabelJob non supportata")
        try:
            UUID(self.job_id)
        except ValueError, TypeError, AttributeError:
            raise ValueError("Identificativo lavoro non valido") from None
        if (
            not isinstance(self.items, tuple)
            or not 1 <= len(self.items) <= 500
            or any(not isinstance(i, LabelItem) for i in self.items)
            or sum(i.copies for i in self.items) > 5000
        ):
            raise ValueError("Dimensione del lavoro non valida")
        if type(self.single_label) is not bool:
            raise ValueError("Opzione di impaginazione non valida")
        if any(item.layout is not None for item in self.items) and (
            not self.single_label or any(item.layout is None for item in self.items)
        ):
            raise ValueError("Layout delle varianti non coerenti con l'etichetta unica")
        if self.template_id is not None and (
            not isinstance(self.template_id, str)
            or len(self.template_id) > 120
            or any(
                c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
                for c in self.template_id
            )
        ):
            raise ValueError("Identificatore template non valido")
        if any(
            type(t) not in (int, float) or not math.isfinite(t)
            for t in (self.created_at, self.expires_at)
        ):
            raise ValueError("Scadenza lavoro non valida")
        if not 0 < self.expires_at - self.created_at <= 600:
            raise ValueError("Durata lavoro non valida")

    def check_fresh(self):
        now = time.time()
        if self.created_at > now + 30 or self.expires_at < now:
            raise ValueError("Lavoro scaduto: riaprirlo dal gestionale")

    def to_bytes(self):
        payload = json.dumps(asdict(self), ensure_ascii=False, allow_nan=False).encode("utf-8")
        if len(payload) > MAX_BYTES:
            raise ValueError("Lavoro troppo grande: ridurre il batch")
        return payload

    @classmethod
    def from_bytes(cls, payload):
        try:
            if not isinstance(payload, bytes) or len(payload) > MAX_BYTES:
                raise ValueError()

            def unique_object(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError()
                    result[key] = value
                return result

            raw = json.loads(payload, object_pairs_hook=unique_object)
            if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
                raise TypeError()
            items = []
            for entry in raw["items"]:
                if entry.get("layout") is not None:
                    layout = dict(entry["layout"])
                    layout["elements"] = tuple(LayoutElement(**e) for e in layout["elements"])
                    entry["layout"] = LabelLayout(**layout)
                items.append(LabelItem(**entry))
            raw["items"] = tuple(items)
            job = cls(**raw)
            job.check_fresh()
            return job
        except ValueError, TypeError, UnicodeError, KeyError, RecursionError, AttributeError:
            # Never surface JSON or validation input containing health data.
            raise ValueError("LabelJob non valido, incompatibile o scaduto") from None

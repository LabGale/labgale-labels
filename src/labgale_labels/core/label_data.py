"""Normalized, presentation-only data for label field substitution."""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from .field_registry import with_aliases


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _ingredients(items: Any) -> str:
    if not isinstance(items, list):
        return ""
    lines = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = next(
            (_text(item.get(k)) for k in ("descrizione", "nome", "denominazione") if item.get(k)),
            "",
        )
        if not name:
            continue
        amount = next(
            (_text(item.get(k)) for k in ("quantita", "quantità") if item.get(k) is not None), ""
        )
        unit = next((_text(item.get(k)) for k in ("unitaMisura", "unita", "um") if item.get(k)), "")
        lines.append(" ".join(part for part in (name, amount, unit) if part))
    return "\n".join(lines)


def _short_date(raw: Any) -> str:
    if not raw:
        return ""
    try:
        return date.fromisoformat(str(raw)).strftime("%d/%m/%y")
    except ValueError:
        return str(raw)


def _count_text(raw: Any) -> str:
    if raw is None:
        return ""
    try:
        count = Decimal(str(raw))
        return format(count.normalize(), "f")
    except InvalidOperation:
        return str(raw)


def _per_unit_quantity(raw: Any, divisor: Decimal) -> str:
    try:
        total = Decimal(str(raw))
    except InvalidOperation, ValueError, TypeError:
        return ""
    if divisor <= 0:
        return ""
    per = total / divisor
    digits = 10 if 0 < abs(per) < Decimal("0.01") else 8
    number = per.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return format(number.normalize(), "f")


def _per_unit_composition(work_order: dict[str, Any]) -> str:
    """Dose per physical unit; never infer it from the `unitaMisura` field.

    For capsules: quantity of each raw ingredient and commercial medicine
    divided by explicit `numeroUnita`. Containers are deliberately excluded.
    """
    # Dose division is currently verified only for the CAPSULE workflow.
    # Other forms (creams, solutions, powders) require a different rule.
    if str(work_order.get("formaFarmaceutica", "")).strip().upper() != "CAPSULE":
        return ""
    try:
        divisor = Decimal(str(work_order.get("numeroUnita")))
    except InvalidOperation, TypeError:
        return ""
    if not divisor.is_finite() or divisor <= 0:
        return ""
    output: list[str] = []
    for collection in ("materiePrime", "specialita"):
        for part in work_order.get(collection) or []:
            if not isinstance(part, dict):
                continue
            name = _text(part.get("descrizione")).strip()
            quantity = part.get("quantitaPrecisione") or part.get("quantita")
            unit = _text(part.get("unitaMisura")).strip()
            if not name or quantity is None or not unit:
                continue
            dose = _per_unit_quantity(quantity, divisor)
            if dose:
                output.append(f"{name} ({dose} {unit})")
    return "; ".join(output)


def _printed_price(raw: Any) -> str:
    """Never guess a price: empty `prezzoMagistrale` means empty PDF field."""
    if raw is None or str(raw).strip() == "":
        return ""
    value = str(raw).strip()
    try:
        decimal = Decimal(value.replace("€", "").replace(" ", "").replace(",", "."))
        if not decimal.is_finite():
            return ""
        return f"Prezzo: € {decimal:.2f}".replace(".", ",")
    except InvalidOperation:
        return ""


@dataclass(frozen=True)
class LabelData:
    values: dict[str, str] = field(default_factory=dict)

    def get(self, key: str) -> str:
        return self.values.get(key, "")

    @classmethod
    def from_documents(cls, work_order: dict, procedure: dict | None = None) -> LabelData:
        procedure = procedure or {}
        prescription = work_order.get("datiRicetta") or {}
        if not isinstance(prescription, dict):
            prescription = {}
        quantity = " ".join(
            filter(
                None,
                (_count_text(work_order.get("numeroUnita")), _text(work_order.get("unitaMisura"))),
            )
        )
        content = " ".join(
            filter(
                None,
                (
                    _count_text(work_order.get("numeroUnita")),
                    _text(
                        work_order.get("formaFarmaceutica") or procedure.get("formaFarmaceutica")
                    ),
                ),
            )
        )
        return cls(
            with_aliases(
                {
                    "farmacia_nome": _text(procedure.get("farmacia_nome")),
                    "farmacia_indirizzo": _text(procedure.get("farmacia_indirizzo")),
                    "farmacia_telefono": _text(procedure.get("farmacia_telefono")),
                    "titolo_monografia": _text(
                        work_order.get("titoloMonografia") or procedure.get("titoloMonografia")
                    ),
                    "composizione_etichetta": _text(
                        work_order.get("composizioneEtichetta")
                        or procedure.get("composizioneEtichetta")
                    ),
                    "nome_preparazione": _text(work_order.get("titolo") or procedure.get("titolo")),
                    "composizione": _ingredients(
                        (work_order.get("materiePrime") or [])
                        + (work_order.get("specialita") or [])
                    ),
                    "forma_farmaceutica": _text(
                        work_order.get("formaFarmaceutica") or procedure.get("formaFarmaceutica")
                    ),
                    "posologia": _text(prescription.get("posologia")),
                    "modalita_uso": _text(work_order.get("uso") or procedure.get("uso")),
                    "numero_lotto": _text(work_order.get("numeroProgressivo")),
                    "data_preparazione": _text(work_order.get("dataPreparazione")),
                    "data_scadenza": _text(work_order.get("scadenza")),
                    "quantita": quantity,
                    "avvertenze": _text(
                        work_order.get("avvertenze") or procedure.get("avvertenze")
                    ),
                    "conservazione": _text(
                        work_order.get("conservazione") or procedure.get("conservazione")
                    ),
                    "medico": _text(prescription.get("medico")),
                    "paziente": _text(prescription.get("paziente")),
                    "procedura_codice": _text(work_order.get("proceduraCodice")),
                    "contenuto": content,
                    "composizione_per_unita": _per_unit_composition(work_order),
                    "avvertenze_compatto": " - ".join(
                        line.strip()
                        for line in _text(
                            work_order.get("avvertenze") or procedure.get("avvertenze")
                        ).splitlines()
                        if line.strip()
                    ),
                    "data_preparazione_breve": _short_date(work_order.get("dataPreparazione")),
                    "data_scadenza_breve": _short_date(work_order.get("scadenza")),
                    "prezzo_visualizzato": _printed_price(work_order.get("prezzoMagistrale")),
                }
            )
        )

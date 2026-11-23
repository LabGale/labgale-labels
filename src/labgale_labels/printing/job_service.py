"""Lossless pagination of normalized jobs using an explicit flow-text template."""

from dataclasses import dataclass
from math import floor

from reportlab.pdfgen import canvas

from ..core.document import LabelDocument
from ..core.elements import TextElement
from ..core.field_registry import with_aliases
from ..core.render_validation import validate_rendered_text
from ..core.renderer import PdfLabelRenderer
from ..core.text_layout import text_lines
from ..core.units import mm_to_pt
from ..core.validation import validate_document
from ..integration.contract import LabelJob
from .profile import PrintProfile

CAPTIONS = {
    "farmacia_ragione_sociale": "Ragione sociale",
    "farmacia_indirizzo": "Indirizzo",
    "farmacia_telefono": "Tel.",
    "farmacia_partita_iva": "P. IVA",
    "nome_preparazione": "Preparazione",
    "titolo_monografia": "Riferimento",
    "lotto_effettivo": "Lotto",
    "data_preparazione": "Preparato il",
    "data_scadenza": "Scadenza",
    "paziente": "Paziente",
    "medico": "Medico",
    "specie_animale": "Specie",
    "via_veterinaria": "Via veterinaria",
    "forma_farmaceutica": "Forma",
    "contenuto": "Contenuto",
    "composizione_base": "Base della composizione",
    "composizione_etichetta": "Composizione",
    "posologia": "Posologia",
    "modalita_uso": "Uso",
    "conservazione": "Conservazione",
    "avvertenze": "Avvertenze",
    "flag_speciali": "Indicazioni",
    "tipo_ricetta": "Ricetta",
    "prezzo_visualizzato": "Prezzo",
}


@dataclass(frozen=True)
class JobPage:
    values: dict[str, str]
    item_index: int
    part: int
    parts: int
    copies: int
    document: LabelDocument | None = None


def job_template(category="magistrale"):
    def text(eid, field, y, h, pt, bold=False):
        return {
            "id": eid,
            "type": "text",
            "field": field,
            "position": {"x_mm": 2, "y_mm": y},
            "size": {"width_mm": 53, "height_mm": h},
            "style": {"font_size_pt": pt, "bold": bold},
        }

    return LabelDocument.from_json_dict(
        {
            "schema_version": 1,
            "template_id": f"labgale-job-{category}-57x31",
            "name": f"LabGale · {category} · flusso 57 × 31",
            "category": category,
            "description": "Lavori LabGale: contenuto completo su parti numerate a 6 pt.",
            "dimensions": {"width_mm": 57, "height_mm": 31},
            "elements": [
                text("job-header", "job_intestazione", 1.5, 6, 6, True),
                text("job-flow", "job_contenuto", 8, 18, 6),
                text("job-part", "job_parte", 27.5, 2.5, 6),
            ],
        }
    )


def values_for_item(item):
    values = with_aliases(item.values)
    values.update(
        composizione=item.values["composizione_etichetta"],
        composizione_per_unita=item.values["composizione_etichetta"],
        data_preparazione_breve=item.values["data_preparazione"],
        data_scadenza_breve=item.values["data_scadenza"],
        quantita=item.values["contenuto"],
    )
    return values


def plan_job(job: LabelJob, document: LabelDocument) -> list[JobPage]:
    flow = [
        e
        for e in document.elements
        if e.visible
        and isinstance(e, TextElement)
        and (e.field == "job_contenuto" or e.text == "{{job_contenuto}}")
    ]
    fields = {e.field for e in document.elements if e.visible and isinstance(e, TextElement)}
    if len(flow) != 1 or not {"job_intestazione", "job_parte"} <= fields:
        raise ValueError(
            "Per i lavori LabGale scegliere un modello «flusso» oppure aggiungere "
            "i campi job_intestazione, job_contenuto e job_parte. "
            "Il testo completo non può essere omesso."
        )
    box = flow[0]
    if box.style.font_size_pt < 6:
        raise ValueError("Il testo del lavoro richiede almeno 6 pt")
    capacity = (
        floor(
            (mm_to_pt(box.size.height_mm) - box.style.font_size_pt) / (1.2 * box.style.font_size_pt)
        )
        + 1
    )
    if capacity < 1:
        raise ValueError("Riquadro del contenuto troppo basso")
    pages = []
    for index, item in enumerate(job.items):
        values = values_for_item(item)
        body = "\n".join(
            f"{caption}: {item.values[key]}"
            for key, caption in CAPTIONS.items()
            if item.values.get(key, "").strip()
        )
        try:
            body.encode("cp1252")
        except UnicodeEncodeError:
            raise ValueError(
                "Il testo contiene caratteri non supportati dai font PDF disponibili"
            ) from None
        lines = text_lines(body, box)
        parts = (len(lines) + capacity - 1) // capacity
        if job.single_label and parts > 1:
            raise ValueError("Il contenuto richiede più etichette: disattivare «Etichetta unica»")
        for part in range(parts):
            data = dict(
                values,
                job_intestazione=f"{item.values['farmacia_nome']}\n"
                f"N. {item.values['numero_lotto']}",
                job_contenuto="\n".join(lines[part * capacity : (part + 1) * capacity]),
                job_parte=f"Parte {part + 1}/{parts}",
            )
            errors = [
                i
                for i in validate_document(document) + validate_rendered_text(document, data)
                if i.severity == "error"
            ]
            if errors:
                raise ValueError("; ".join(i.message for i in errors))
            pages.append(JobPage(data, index, part + 1, parts, item.copies))
    if sum(p.copies for p in pages) > 20000:
        raise ValueError("Troppe etichette: ridurre il batch")
    return pages


def generate_job(job, document, output_path, *, profile=None, documents=None):
    from ..integration.editable_layout import (
        has_editable_layout,
        layout_document,
        validate_editable_layout,
    )

    if has_editable_layout(job):
        documents = documents or [layout_document(item) for item in job.items]
        if len(documents) != len(job.items):
            raise ValueError("Numero di documenti del lavoro non valido")
        pages = []
        for index, (item, working) in enumerate(zip(job.items, documents, strict=True)):
            if working.dimensions != document.dimensions:
                raise ValueError("Le varianti devono avere le stesse dimensioni")
            values = with_aliases(item.values)
            errors = [i for i in validate_editable_layout(working, values) if i.severity == "error"]
            if errors:
                raise ValueError("; ".join(i.message for i in errors))
            pages.append(JobPage(values, index, 1, 1, item.copies, working))
    else:
        pages = plan_job(job, document)  # Validate everything before creating a PDF.
    profile = profile or PrintProfile()
    w, h = document.dimensions.width_mm, document.dimensions.height_mm
    pw, ph = (210, 297) if profile.media == "a4" else (w, h)
    margin = profile.margin_mm if profile.media == "a4" else 0
    cols = floor((pw - 2 * margin + profile.gap_x_mm) / (w + profile.gap_x_mm))
    rows = floor((ph - 2 * margin + profile.gap_y_mm) / (h + profile.gap_y_mm))
    if min(cols, rows) < 1:
        raise ValueError("Etichetta troppo grande per il supporto")
    if sum(page.copies for page in pages) * profile.copies > 20000:
        raise ValueError("Troppe copie: ridurre il batch")
    by_item = {index: [] for index in range(len(job.items))}
    for page in pages:
        by_item[page.item_index].append(page)
    sequence = [
        page
        for item_index, item in enumerate(job.items)
        for _ in range(item.copies * profile.copies)
        for page in by_item[item_index]
    ]
    positions = []
    for i, page in enumerate(sequence):
        slot = i % (cols * rows)
        x = margin + slot % cols * (w + profile.gap_x_mm) + profile.offset_x_mm
        y = margin + slot // cols * (h + profile.gap_y_mm) + profile.offset_y_mm
        if x < 0 or y < 0 or x + w > pw + 0.001 or y + h > ph + 0.001:
            raise ValueError("Offset porta l’etichetta fuori dal supporto")
        positions.append((page, x, y))
    pdf = canvas.Canvas(str(output_path), pagesize=(mm_to_pt(pw), mm_to_pt(ph)))
    renderer = PdfLabelRenderer()
    for i, (page, x, y) in enumerate(positions):
        if i and i % (cols * rows) == 0:
            pdf.showPage()
        pdf.saveState()
        pdf.translate(mm_to_pt(x), mm_to_pt(ph - y - h))
        renderer.draw_label(pdf, page.document or document, page.values)
        pdf.restoreState()
    pdf.showPage()
    pdf.save()
    return str(output_path)


def template_for_job(job):
    from ..integration.editable_layout import has_editable_layout, layout_document

    if has_editable_layout(job):
        return layout_document(job.items[0])
    if job.template_id:
        from ..templates.builtin import builtin_catalog

        matches = [
            doc for _, doc in builtin_catalog().entries if doc.template_id == job.template_id
        ]
        if len(matches) != 1:
            raise ValueError("Il modello predefinito non è disponibile o è ambiguo")
        return matches[0]
    return job_template(job.items[0].category)

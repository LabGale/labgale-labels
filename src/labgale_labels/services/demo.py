from ..core.document import LabelDocument
from ..printing.pdf_service import PdfService


def create_demo_pdf(output_path: str) -> str:
    document = LabelDocument.from_json_dict(
        {
            "schema_version": 1,
            "template_id": "demo_70x40",
            "name": "Demo etichetta",
            "category": "generic",
            "dimensions": {"width_mm": 70, "height_mm": 40, "orientation": "landscape"},
            "elements": [
                {
                    "id": "title",
                    "type": "text",
                    "field": "nome_preparazione",
                    "position": {"x_mm": 3, "y_mm": 3},
                    "size": {"width_mm": 64, "height_mm": 7},
                    "style": {"font_size_pt": 10, "bold": True, "alignment": "center"},
                },
                {
                    "id": "body",
                    "type": "text",
                    "field": "posologia",
                    "position": {"x_mm": 3, "y_mm": 13},
                    "size": {"width_mm": 64, "height_mm": 12},
                    "style": {"font_size_pt": 8},
                },
            ],
        }
    )
    return PdfService().generate(
        document,
        {
            "nome_preparazione": "Preparazione galenica dimostrativa",
            "posologia": "Esempio dimostrativo - verificare i dati prima dell'uso.",
        },
        output_path,
    )

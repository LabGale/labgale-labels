from labgale_labels.core.document import LabelDocument
from labgale_labels.core.validation import validate_document


def test_document_and_bounds_validation():
    document = LabelDocument.from_json_dict(
        {
            "schema_version": 1,
            "template_id": "test",
            "name": "Test",
            "dimensions": {"width_mm": 70, "height_mm": 40},
            "elements": [
                {
                    "id": "t1",
                    "type": "text",
                    "field": "nome_preparazione",
                    "position": {"x_mm": 3, "y_mm": 3},
                    "size": {"width_mm": 64, "height_mm": 6},
                    "style": {"font_size_pt": 9},
                }
            ],
        }
    )
    assert validate_document(document) == []

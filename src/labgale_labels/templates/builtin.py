"""Built-in label templates, distributed with the Python package."""

from importlib.resources import files

from ..core.document import LabelDocument
from .catalog import discover_templates, read_template


def magistrale_capsule_template() -> LabelDocument:
    return builtin_template("magistrale_capsule_57x31")


def magistrale_demo_values() -> dict[str, str]:
    """Fictional identities, real-looking non-personal quantities for the layout demo.

    No production order or patient details are queried or saved by the editor.
    """
    return {
        "paziente": "Mario Rossi",
        "medico": "Dott. A. Bianchi",
        "contenuto": "60 CAPSULE",
        "posologia": "secondo posologia medica",
        "composizione_per_unita": (
            "LATTOSIO SPRAY DRIED PH.EUR. (0.24166667 g); "
            "CAPSULE N. 2 BIANCO/ROSSO (1 pz); "
            "CLOPIDOGREL TEVA*28CPR RIV75MG (0.0050666667 g)"
        ),
        "avvertenze_compatto": (
            "Tenere fuori dalla portata dei bambini - Conservare al riparo dalla luce - "
            "Tenere lontano da fonti di calore - Non disperdere nell'ambiente"
        ),
        "modalita_uso": "USO ORALE",
        "numero_lotto": "ESEMPIO",
        "data_preparazione_breve": "06/11/26",
        "data_scadenza_breve": "05/05/27",
        "prezzo_visualizzato": "",
    }


def builtin_directory():
    return files("labgale_labels.templates").joinpath("builtins")


def builtin_catalog():
    return discover_templates(builtin_directory())


def builtin_template(key: str) -> LabelDocument:
    # Resolve only children found inside the resource directory; keys never
    # become arbitrary paths. Refresh from disk on every call.
    for resource in builtin_directory().iterdir():
        if (
            resource.is_file()
            and resource.name.lower().endswith(".json")
            and resource.name.rsplit(".", 1)[0] == key
        ):
            return read_template(resource)
    raise ValueError(f"Modello non disponibile: {key}")


def default_template() -> LabelDocument:
    catalog = builtin_catalog()
    if catalog.entries:
        return next(
            (
                doc
                for resource, doc in catalog.entries
                if resource.name == "magistrale_capsule_57x31.json"
            ),
            catalog.entries[0][1],
        )
    from ..core.editor import starter_document

    return starter_document()


def nbp_demo_values() -> dict[str, str]:
    return {
        "farmacia_nome": "FARMACIA ESEMPIO",
        "farmacia_indirizzo": "Via Esempio 1, Città",
        "farmacia_telefono": "000 000000",
        "medico": "Dott. A. Bianchi",
        "paziente": "Mario Rossi",
        "titolo_monografia": "Titolo monografia da verificare",
        "contenuto": "60 capsule",
        "numero_lotto": "DEMO-001",
        "data_preparazione_breve": "11/11/26",
        "data_scadenza_breve": "[da validare]",
        "composizione_etichetta": "[Attivi: dose e base di riferimento]\n[Eccipienti: denominazioni comuni]",
        "modalita_uso": "[Via di somministrazione]",
        "posologia": "[Istruzioni da validare]",
        "conservazione": "[Condizioni da validare]",
        "avvertenze": "[Precauzioni e smaltimento se necessari]",
        "prezzo_visualizzato": "",
    }

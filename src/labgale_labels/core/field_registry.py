from dataclasses import dataclass


@dataclass(frozen=True)
class FieldDefinition:
    key: str
    label: str
    description: str = ""
    source: str = "work_order"


FIELD_REGISTRY = {
    item.key: item
    for item in [
        FieldDefinition("farmacia_nome", "Nome farmacia"),
        FieldDefinition("farmacia_indirizzo", "Indirizzo farmacia"),
        FieldDefinition("farmacia_telefono", "Telefono farmacia"),
        FieldDefinition("titolo_monografia", "Titolo monografia officinale"),
        FieldDefinition(
            "composizione_etichetta",
            "Composizione verificata per etichetta",
            "Attivi quantitativi con base di riferimento; eccipienti qualitativi",
        ),
        FieldDefinition("nome_preparazione", "Nome preparazione"),
        FieldDefinition("composizione", "Composizione"),
        FieldDefinition("forma_farmaceutica", "Forma farmaceutica"),
        FieldDefinition("posologia", "Posologia"),
        FieldDefinition("modalita_uso", "Modalità d'uso"),
        FieldDefinition("numero_lotto", "Numero progressivo (riferimento interno)"),
        FieldDefinition("data_preparazione", "Data preparazione"),
        FieldDefinition("data_scadenza", "Data limite di utilizzazione"),
        FieldDefinition("quantita", "Quantità"),
        FieldDefinition("avvertenze", "Avvertenze"),
        FieldDefinition("conservazione", "Conservazione"),
        FieldDefinition("medico", "Medico"),
        FieldDefinition("paziente", "Paziente"),
        FieldDefinition("procedura_codice", "Codice procedura"),
        FieldDefinition("contenuto", "Contenuto (unità e forma)"),
        FieldDefinition("composizione_per_unita", "Composizione per unità"),
        FieldDefinition("data_preparazione_breve", "Data preparazione gg/mm/aa"),
        FieldDefinition("data_scadenza_breve", "Scadenza gg/mm/aa"),
        FieldDefinition("avvertenze_compatto", "Avvertenze su una riga"),
        FieldDefinition("prezzo_visualizzato", "Prezzo etichetta, se disponibile"),
    ]
}


for key, label in {
    "farmacia_ragione_sociale": "Ragione sociale",
    "farmacia_partita_iva": "Partita IVA",
    "lotto_effettivo": "Lotto officinale",
    "composizione_base": "Base quantitativa della composizione",
    "specie_animale": "Specie animale",
    "via_veterinaria": "Via veterinaria",
    "flag_speciali": "Indicazioni speciali",
    "tipo_ricetta": "Tipo ricetta",
    "job_intestazione": "LabGale: farmacia e progressivo",
    "job_contenuto": "LabGale: contenuto completo impaginato",
    "job_parte": "LabGale: numero parte",
}.items():
    FIELD_REGISTRY[key] = FieldDefinition(key, label)

FIELD_ALIASES = {
    "farmacia.nome": "farmacia_nome",
    "farmacia.indirizzo": "farmacia_indirizzo",
    "farmacia.telefono": "farmacia_telefono",
    "preparazione.numero_progressivo": "numero_lotto",
    "preparazione.titolo": "nome_preparazione",
    "preparazione.forma_farmaceutica": "forma_farmaceutica",
    "preparazione.quantita": "contenuto",
    "preparazione.data_preparazione": "data_preparazione",
    "preparazione.scadenza": "data_scadenza",
    "ricetta.paziente": "paziente",
    "ricetta.medico": "medico",
    "ricetta.posologia": "posologia",
    "preparazione.composizione": "composizione_etichetta",
    "preparazione.avvertenze": "avvertenze",
    "preparazione.uso": "modalita_uso",
    "preparazione.prezzo": "prezzo_visualizzato",
}
for alias, original in FIELD_ALIASES.items():
    source = FIELD_REGISTRY[original]
    FIELD_REGISTRY[alias] = FieldDefinition(alias, source.label, source.description)


def with_aliases(values):
    return {**values, **{alias: values.get(key, "") for alias, key in FIELD_ALIASES.items()}}

# Generare modelli JSON per LabGale Labels tramite AI

Guida compatibile con **LabGale Labels 0.6.3**, verificata sul codice del progetto.
Il formato del documento usa **`schema_version: 1`**: il numero di schema non è la versione dell'applicazione.

## 1. Procedura rapida

1. Fornisci questo documento all'AI, come allegato o testo incollato.
2. Copia il prompt della sezione 9 e completa le richieste di formato e contenuto.
3. Chiedi un solo documento JSON per modello e salvalo in un file UTF-8 con estensione `.json`.
4. Nell'app usa l'icona **Importa JSON** (cartella aperta nella barra superiore).
5. Controlla il layout, attiva l'anteprima dati e genera il PDF. Un JSON importabile non garantisce che testi di qualsiasi lunghezza entrino nei riquadri.
6. Usa **Salva modello** per conservarlo nella libreria personale. L'importazione, da sola, non lo aggiunge alla libreria.

Per modificare un modello già buono, esportalo dall'app e fornisci all'AI quel JSON insieme a questa guida. Chiedi di conservare ID, binding e dimensioni che non devono cambiare.

**Template e dati sono distinti:** il JSON descrive il layout e i riferimenti ai campi, non è un foglio di lavorazione MongoDB. Non inserire nomi reali di pazienti, dosaggi di esempio o date inventate nei modelli riutilizzabili.

## 2. Struttura del documento

La radice deve essere **un oggetto**, non una lista e non un oggetto contenente una chiave `template`.

| Proprietà | Tipo e significato |
|---|---|
| `schema_version` | Intero: sempre `1`. |
| `template_id` | Stringa identificativa del modello. Per un modello nuovo scegline una nuova, ad esempio `ai-crema-57x31-001`. |
| `name` | Nome leggibile nella libreria. |
| `description` | Stringa facoltativa; descrive il modello e gli eventuali requisiti di utilizzo. |
| `category` | Stringa. Categorie UI: `magistrale`, `officinale`, `capsule`, `creme`, `soluzioni`, `liquidi`, `contenitori`, `generic`. |
| `dimensions` | Oggetto con `width_mm`, `height_mm`, `orientation`. |
| `elements` | Lista degli elementi, massimo 500. Ogni elemento deve avere un ID distinto. |
| `safety_margin_mm` | Numero non negativo. Default `0`; si può usare `0.5` o `1` se il layout lo consente. |
| `print_profile` | Oggetto facoltativo con le impostazioni di stampa descritte sotto. |
| `created_at`, `modified_at` | Facoltativi: `null` oppure data/ora ISO 8601, preferibilmente con fuso. Si possono omettere: la libreria li gestisce al salvataggio. |

Le categorie organizzano i modelli, ma non ne cambiano automaticamente il contenuto. I controlli dati farmaceutici specifici attualmente distinguono `magistrale` e `officinale`: la categoria `capsule` non equivale automaticamente a `magistrale`.

### Dimensioni e coordinate

- Dimensioni dell'etichetta, posizioni e riquadri: **millimetri**.
- Font e spessore dei bordi: **punti tipografici**, non pixel. Un punto equivale a circa 0,3528 mm.
- Origine `(0, 0)` nell'angolo **in alto a sinistra**; X cresce verso destra, Y verso il basso.
- `width_mm` e `height_mm` del documento devono essere maggiori di zero e non superiori a 500.
- `orientation`: `landscape` per un'etichetta più larga che alta, `portrait` per una più alta che larga. Questa proprietà non ruota automaticamente gli elementi: vanno impostate correttamente le dimensioni.
- Per 57 × 31 mm: `width_mm: 57`, `height_mm: 31`, `orientation: "landscape"`.
- Per ciascun elemento: `x_mm >= 0`, `y_mm >= 0`, larghezza e altezza positive, `x_mm + width_mm <= 57` e `y_mm + height_mm <= 31` nell'esempio 57 × 31.
- Il margine di sicurezza segnala gli elementi troppo vicini ai bordi; non aggiunge spazio né riposiziona automaticamente il contenuto.
- L'ordine nella lista è l'ordine di sovrapposizione: gli elementi successivi sono disegnati sopra i precedenti. Metti sfondi e riquadri prima dei testi.

### Proprietà comuni agli elementi

Obbligatorie: `id`, `type`, `position`, `size`.

`position` contiene `x_mm` e `y_mm`; `size` contiene `width_mm` e `height_mm`.

Facoltative: `name` (nome nei livelli), `visible` (default `true`), `locked` (default `false`), `group_id` (default `null`). Uno stesso `group_id` associa più elementi per il movimento in gruppo; non crea un elemento contenitore.

**Non inventare proprietà aggiuntive.** A livello documento, elemento e profilo stampa le chiavi sconosciute vengono rifiutate. Alcune chiavi sconosciute negli oggetti annidati possono essere ignorate: non significa che siano supportate.

## 3. Testo e campi dinamici

Un campo dinamico ha **`type: "text"`**, non `type: "field"`.

### Testo statico oppure testo con segnaposto

```json
{
  "id": "riga_paziente",
  "name": "Paziente",
  "type": "text",
  "position": {"x_mm": 1.5, "y_mm": 6},
  "size": {"width_mm": 54, "height_mm": 4},
  "text": "Paziente: {{paziente}}",
  "style": {"font_family": "Helvetica", "font_size_pt": 6, "color": "#000000", "bold": false, "italic": false, "alignment": "left"}
}
```

`text` può contenere uno o più segnaposto: `"Prep.: {{data_preparazione_breve}} · Entro: {{data_scadenza_breve}}"`.
Per un ritorno a capo usa `\n` all'interno della stringa JSON, non un'interruzione di riga non codificata.

### Un elemento collegato a un solo campo

```json
{
  "id": "nome_farmacia",
  "type": "text",
  "position": {"x_mm": 1.5, "y_mm": 1},
  "size": {"width_mm": 54, "height_mm": 3},
  "field": "farmacia_nome",
  "style": {"font_size_pt": 7, "bold": true, "alignment": "center"}
}
```

`field` contiene il nome della chiave **senza** parentesi graffe. In questa modalità viene stampato solo il suo valore. Per anteporre una dicitura come “Paziente:” usa invece `text` con un segnaposto.

Scegli una modalità: `field` oppure `text`. Se entrambi sono valorizzati, `field` ha precedenza nel rendering. Nei modelli generati dall'AI è meglio non creare questa ambiguità.

### Stili realmente supportati

| Chiave in `style` | Valori |
|---|---|
| `font_family` | `Helvetica`, `Times-Roman`, `Courier`. Default `Helvetica`. |
| `font_size_pt` | Numero positivo; default `8`. |
| `color` | Colore esadecimale a sei cifre, ad esempio `#000000`. |
| `bold` | `true` o `false`. |
| `italic` | `true` o `false`. |
| `alignment` | `left`, `center`, `right`. |

Non usare Arial, font scaricati, HTML, CSS, allineamento giustificato, auto-fit, padding o rotazione come proprietà del testo: non sono implementati nel formato attuale.

## 4. Catalogo dei campi dinamici

Usa soltanto le chiavi riportate qui. La presenza nel catalogo non garantisce che il valore sia disponibile in ogni lavorazione.

### Chiavi principali

| Chiave | Significato |
|---|---|
| `farmacia_nome` | Nome farmacia |
| `farmacia_indirizzo` | Indirizzo farmacia |
| `farmacia_telefono` | Telefono farmacia |
| `titolo_monografia` | Titolo monografia officinale |
| `composizione_etichetta` | Composizione verificata per etichetta |
| `nome_preparazione` | Nome preparazione |
| `composizione` | Composizione |
| `forma_farmaceutica` | Forma farmaceutica |
| `posologia` | Posologia |
| `modalita_uso` | Modalità d'uso |
| `numero_lotto` | Numero progressivo (riferimento interno) |
| `data_preparazione` | Data preparazione |
| `data_scadenza` | Data limite di utilizzazione |
| `quantita` | Quantità |
| `avvertenze` | Avvertenze |
| `conservazione` | Conservazione |
| `medico` | Medico |
| `paziente` | Paziente |
| `procedura_codice` | Codice procedura |
| `contenuto` | Contenuto (unità e forma) |
| `composizione_per_unita` | Composizione per unità |
| `data_preparazione_breve` | Data preparazione gg/mm/aa |
| `data_scadenza_breve` | Scadenza gg/mm/aa |
| `avvertenze_compatto` | Avvertenze su una riga |
| `prezzo_visualizzato` | Prezzo etichetta, se disponibile |

### Alias strutturati, anch'essi validi

Gli alias sono **chiavi stringa piatte con punti**, non oggetti JSON annidati da inserire nel template. Esempio: `"field": "ricetta.paziente"` o `"text": "Paziente: {{ricetta.paziente}}"`.

| Alias | Chiave equivalente |
|---|---|
| `farmacia.nome` | `farmacia_nome` |
| `farmacia.indirizzo` | `farmacia_indirizzo` |
| `farmacia.telefono` | `farmacia_telefono` |
| `preparazione.numero_progressivo` | `numero_lotto` |
| `preparazione.titolo` | `nome_preparazione` |
| `preparazione.forma_farmaceutica` | `forma_farmaceutica` |
| `preparazione.quantita` | `contenuto` |
| `preparazione.data_preparazione` | `data_preparazione` |
| `preparazione.scadenza` | `data_scadenza` |
| `ricetta.paziente` | `paziente` |
| `ricetta.medico` | `medico` |
| `ricetta.posologia` | `posologia` |
| `preparazione.composizione` | `composizione_etichetta` |
| `preparazione.avvertenze` | `avvertenze` |
| `preparazione.uso` | `modalita_uso` |
| `preparazione.prezzo` | `prezzo_visualizzato` |

### Distinzioni importanti per l'AI

- `contenuto`: numero di unità più forma farmaceutica, ad esempio “60 CAPSULE”. `quantita` segue numero unità e unità di misura del record: non sono sinonimi. L'alias `preparazione.quantita` corrisponde a **`contenuto`**.
- `composizione`: riunisce materie prime e specialità con le quantità presenti nei dati.
- `composizione_per_unita`: calcolo storico per le sole CAPSULE; divide le quantità dei componenti per `numeroUnita`. La massa della specialità impiegata **non è automaticamente la dose del principio attivo**.
- `composizione_etichetta`: testo esplicito verificato per l'etichetta. È la scelta del modello NBP. L'alias `preparazione.composizione` corrisponde a questo campo.
- `prezzo_visualizzato` contiene già la dicitura e il simbolo monetario quando il prezzo esiste: non aggiungere “Prezzo: €” una seconda volta.
- `data_preparazione_breve` e `data_scadenza_breve` sono date in formato gg/mm/aa. L'AI deve usare i riferimenti, non assegnare date o calcolare validità.
- Nessuna espressione o trasformazione nei segnaposto: niente `{{paziente.upper()}}`, divisioni, formattatori o accesso a Python. Il motore sostituisce solo chiavi registrate.
- Un valore assente non viene inventato. In anteprima con dati reali e in esportazione operativa possono comparire errori di dato mancante. Prezzo e paziente, ove non indicato, sono gestiti come opzionali dai controlli attuali.

## 5. Forme, immagini e codici

Gli esempi di questa sezione sono **singoli elementi da inserire in `elements`**, non file completi importabili.

### Linea orizzontale

```json
{
  "id": "separatore",
  "type": "line",
  "position": {"x_mm": 1.5, "y_mm": 5},
  "size": {"width_mm": 54, "height_mm": 0.3},
  "stroke_width_pt": 0.4,
  "stroke_color": "#000000"
}
```

La linea è disegnata orizzontalmente al centro dell'altezza del riquadro. `size.height_mm` non è lo spessore del tratto: quello è `stroke_width_pt`. Le linee verticali e la rotazione non sono supportate da questo tipo.

### Rettangolo

```json
{
  "id": "cornice",
  "type": "rectangle",
  "position": {"x_mm": 1, "y_mm": 1},
  "size": {"width_mm": 55, "height_mm": 29},
  "stroke_width_pt": 0.5,
  "stroke_color": "#000000",
  "fill_color": null
}
```

Per le forme usa proprietà dirette, non `style`. `fill_color: null` lascia l'interno trasparente. Se usi un riempimento, scegli un colore esadecimale a sei cifre.

### QR e Code128

```json
{
  "id": "qr_riferimento",
  "type": "qr",
  "position": {"x_mm": 43, "y_mm": 16},
  "size": {"width_mm": 12, "height_mm": 12},
  "value": "{{numero_lotto}}"
}
```

Per Code128 usa `type: "barcode"`, un riquadro sufficientemente largo e un `value` composto da testo ASCII stampabile. Non usare `field` per questi elementi: i riferimenti dinamici sono nei segnaposto di `value`. Il limite di `value` è 2.000 caratteri, ma la capacità pratica e la leggibilità possono richiedere molto meno. Un QR non sostituisce le informazioni da stampare in chiaro. Verifica la scansione sulla stampa reale.

### Immagine/logo

`type: "image"` accetta `image_base64` con i byte di un'immagine realmente codificati in base64. Non usare un percorso, un URL, un prefisso `data:image/...;base64,` o una stringa inventata.

Se il logo non è fornito, chiedi all'AI di lasciare spazio libero e caricalo poi dall'editor. Non aggiungere un elemento `image` vuoto al modello finale: il PDF lo segnalerà come immagine non valida. Limite del campo base64: 2.000.000 caratteri; il caricamento UI accetta PNG/JPEG fino a 1,4 MB e l'intero JSON importato deve rientrare nel limite complessivo indicato sotto.

## 6. Profilo di stampa

```json
{
  "media": "label",
  "copies": 1,
  "margin_mm": 5,
  "gap_x_mm": 2,
  "gap_y_mm": 2,
  "offset_x_mm": 0,
  "offset_y_mm": 0
}
```

Questo oggetto va nel campo radice `print_profile`.

- `media`: `label` per il PDF nelle dimensioni dell'etichetta oppure `a4` per una griglia di etichette su fogli A4.
- `copies`: intero da 1 a 500.
- `margin_mm`, `gap_x_mm`, `gap_y_mm`: numeri non negativi; margine e spazi della griglia A4. Il margine A4 non è il margine interno dell'etichetta.
- `offset_x_mm`, `offset_y_mm`: calibrazione in mm; positivo verso destra/in basso. Inizia da zero. Non usare offset per correggere un layout progettato male.
- Anche scegliendo A4, `dimensions` descrive sempre **la singola etichetta**, non il foglio A4.
- Zoom e panoramica dell'editor non fanno parte del template e non cambiano il PDF.

## 7. Leggibilità e controlli

Per 57 × 31 mm progetta con poche sezioni e righe essenziali. Preferisci 6–8 pt dove possibile; sotto 5 pt l'app segnala un avviso. Non ridurre il font automaticamente pur di far entrare tutto.

Il motore PDF controlla altezza del testo, ritorni a capo e parole troppo larghe. In caso di overflow l'esportazione viene bloccata. L'importazione JSON non equivale a una verifica dell'ingombro con tutti i dati reali: prova testi realistici e anche nomi/composizioni più lunghi del solito.

Il PDF resta il riferimento tipografico. Per una verifica fisica stampa al 100% / dimensioni effettive. Un layout tecnicamente valido non certifica correttezza farmaceutica o conformità normativa.

Per un modello magistrale/officinale parti preferibilmente da un modello NBP esportato dall'app e conserva le informazioni necessarie. Se la principale richiama un'etichetta aggiuntiva per uso e conservazione, quella aggiuntiva va effettivamente predisposta. L'AI non deve inventare composizioni, dosi o date.

## 8. Esempio completo importabile: magistrale 57 × 31 mm

È una base derivata dal modello presalvato dell'app, con riferimenti dinamici e senza dati personali. Richiede l'etichetta istruzioni aggiuntive prevista dal modello. La versione qui sotto è stata caricata con `LabelDocument` e verificata con i controlli geometrici e di ingombro testo usando dati dimostrativi.

Copia **solo l'oggetto JSON** in `magistrale-ai-57x31.json`.

```json
{
  "schema_version": 1,
  "template_id": "ai-magistrale-57x31-esempio-001",
  "name": "Magistrale 57 × 31 — base per AI",
  "description": "Base modificabile. Da accompagnare al modello istruzioni aggiuntive compilato.",
  "print_profile": {
    "media": "label",
    "copies": 1,
    "margin_mm": 5.0,
    "gap_x_mm": 2.0,
    "gap_y_mm": 2.0,
    "offset_x_mm": 0.0,
    "offset_y_mm": 0.0
  },
  "safety_margin_mm": 0.5,
  "category": "magistrale",
  "dimensions": {
    "width_mm": 57.0,
    "height_mm": 31.0,
    "orientation": "landscape"
  },
  "elements": [
    {
      "id": "pharmacy_name",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 0.7
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 2.5
      },
      "text": "{{farmacia_nome}}",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 6.5,
        "bold": true,
        "italic": false,
        "alignment": "left"
      }
    },
    {
      "id": "pharmacy_address",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 3.3
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 2.3
      },
      "text": "{{farmacia_indirizzo}} · Tel. {{farmacia_telefono}}",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 5.0,
        "bold": false,
        "italic": false,
        "alignment": "left"
      }
    },
    {
      "id": "identity",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 5.9
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 4.5
      },
      "text": "Medico: {{medico}}; Paz.: {{paziente}}",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 5.8,
        "bold": true,
        "italic": false,
        "alignment": "left"
      }
    },
    {
      "id": "content",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 10.5
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 2.5
      },
      "text": "{{contenuto}} · {{modalita_uso}}",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 6.0,
        "bold": false,
        "italic": false,
        "alignment": "left"
      }
    },
    {
      "id": "composition",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 13.2
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 7.3
      },
      "text": "{{composizione_etichetta}}",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 6.0,
        "bold": false,
        "italic": false,
        "alignment": "left"
      }
    },
    {
      "id": "children",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 20.8
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 2.3
      },
      "text": "Tenere fuori dalla portata dei bambini",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 5.8,
        "bold": true,
        "italic": false,
        "alignment": "left"
      }
    },
    {
      "id": "instructions",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 23.3
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 2.2
      },
      "text": "Uso e conservazione: etichetta aggiuntiva",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 5.0,
        "bold": false,
        "italic": false,
        "alignment": "left"
      }
    },
    {
      "id": "reference",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 25.7
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 2.1
      },
      "text": "N. {{numero_lotto}} · {{prezzo_visualizzato}}",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 5.0,
        "bold": false,
        "italic": false,
        "alignment": "left"
      }
    },
    {
      "id": "dates",
      "type": "text",
      "position": {
        "x_mm": 1.5,
        "y_mm": 28.0
      },
      "size": {
        "width_mm": 54.0,
        "height_mm": 2.3
      },
      "text": "Prep. {{data_preparazione_breve}} · Entro {{data_scadenza_breve}}",
      "style": {
        "font_family": "Helvetica",
        "color": "#000000",
        "font_size_pt": 5.0,
        "bold": false,
        "italic": false,
        "alignment": "left"
      }
    }
  ]
}
```

Per un modello officinale non basta cambiare `category`: va progettato il contenuto appropriato, incluso il titolo della monografia. Per altri formati ricalcola posizioni e riquadri; non cambiare soltanto le dimensioni lasciando elementi fuori pagina.

## 9. Prompt pronto da dare all'AI

Allega questa guida. Se esiste già un modello simile, allega anche il JSON esportato dall'app. Poi usa il testo seguente, sostituendo i valori tra parentesi quadre.

```text
Genera un modello importabile in LabGale Labels 0.6.3 seguendo esattamente
il formato descritto nella guida allegata. schema_version deve rimanere 1.

Richiesta:
- Dimensioni fisiche: [57] × [31] mm.
- Categoria: [magistrale / officinale / generic / altra categoria prevista].
- Nome modello: [nome].
- Stile: [sobrio, leggibile, bianco e nero, intestazione chiara].
- Contenuti richiesti: [elenco delle sezioni e dei campi dinamici].
- Margine di sicurezza: [0.5] mm, da rispettare nella geometria.
- Supporto: [label], una copia, offset X/Y a zero.
- Eventuale logo: [non fornito: lascia spazio libero e non creare immagini vuote].
- Modello di partenza: [nessuno / JSON allegato da modificare].
- Vincoli da conservare: [dimensioni, binding, elementi o ID da non cambiare].

Regole di output:
1. Restituisci un solo oggetto JSON completo e valido, senza Markdown,
   commenti, spiegazioni, ellissi o proprietà non documentate.
2. Usa soltanto i tipi text, rectangle, line, image, qr, barcode e le proprietà
   ammesse dalla guida. I campi dinamici hanno type text, mai type field.
3. Usa solo le chiavi del catalogo. Per etichette con prefisso usa text con
   {{chiave}}; per un valore puro usa field con il nome senza parentesi.
4. Non inserire dati personali reali o valori sanitari inventati. Non calcolare
   dosaggi, composizioni, scadenze o prezzi: collega i campi previsti.
5. Usa ID distinti per tutti gli elementi e un template_id nuovo se crei un
   nuovo modello. Per modifiche a un modello esistente conserva gli ID invariati.
6. Mantieni ogni elemento entro la pagina e il margine richiesto. Calcola le
   somme X+larghezza e Y+altezza; non usare coordinate in pixel o percentuali.
7. Non inventare font, proprietà CSS, rotazione, auto-fit, allineamento
   giustificato, QR pre-generati in base64 o oggetti MongoDB.
8. Dimensiona i riquadri per testi multilinea realistici. Non usare font sotto
   5 pt per comprimere il contenuto. Se una sola etichetta non basta, indica
   nella description la necessità di un modello aggiuntivo da progettare;
   non presentare la principale come autosufficiente e non omettere dati
   essenziali per farli entrare.
9. Per la composizione destinata all'etichetta usa composizione_etichetta,
   salvo diversa richiesta esplicita. Non equiparare la massa di una specialità
   alla dose del principio attivo.
10. Fai un ultimo controllo di JSON, tipi, ID, binding, limiti geometrici e
    coerenza del formato prima di restituire il documento.
```

### Prompt breve per correggere un JSON già generato

```text
Controlla questo JSON rispetto alla guida LabGale Labels allegata.
Correggi solo gli errori di compatibilità e di layout segnalati: [incolla errori].
Conserva nome, ID, campi dinamici e dimensioni, salvo modifiche indispensabili.
Non inserire dati sanitari di esempio. Restituisci soltanto il JSON completo corretto.

JSON da correggere:
[incolla qui il documento]
```

## 10. Errori frequenti

| Problema | Correzione |
|---|---|
| `Tipo di elemento non supportato` | Usa uno dei sei tipi documentati. “Campo dinamico” è `text`. |
| Chiave aggiuntiva non permessa | Elimina proprietà inventate come `rotation`, `z_index`, `fontSize`, `page` o `background`. |
| Campo dinamico non registrato | Usa una chiave del catalogo, identica anche per maiuscole/minuscole. |
| ID elemento duplicato | Assegna a ogni elemento un `id` distinto. |
| Elemento fuori dai limiti | Verifica posizione più dimensione, non soltanto il punto iniziale. |
| Testo che non entra | Aumenta il riquadro, riorganizza il layout o predisponi un'etichetta aggiuntiva. |
| Dato mancante con lavorazione reale | Verifica i dati e il collegamento: non sostituirli con valori inventati nel template. |
| Logo non valido | Incorpora un'immagine reale dall'editor; niente URL, percorsi o base64 finto. |
| JSON non leggibile | Doppi apici, numeri con punto decimale, `true`/`false`/`null`, nessuna virgola finale. |
| File troppo grande | L'importazione UI accetta al massimo 2.000.000 byte complessivi. Riduci immagini e numero di elementi. |

Non usare `ObjectId(...)`, `Double(...)`, funzioni JavaScript, commenti JSONC o un blocco di codice Markdown all'interno del file `.json`.

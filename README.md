# LabGale Labels 0.7.2

Editor desktop Python 3.14 / Flet 1.1.3 per etichette galeniche. Documenti in
millimetri, JSON e PDF ReportLab. Il progetto usa il client LabGale esistente
quando viene integrato; l'avvio standalone non apre connessioni MongoDB.

## Licenza

LabGale Labels è distribuito con licenza [GNU Affero General Public License
versione 3](LICENSE) (`AGPL-3.0-only`).

## Avvio e verifiche

```bash
python -m pip install -e ".[dev]"
python -m labgale_labels.main
# oppure: labgale-labels
python -m pytest -q
python -m ruff check src tests
python -m ruff format --check src tests
```

Python richiesto: 3.14. Le dipendenze di test includono pypdf. Per generare un
esempio da terminale: `python -m labgale_labels.cli create-demo --output esempio.pdf`.

## Uso dell'editor

La versione 0.6.0 concentra il lavoro sul foglio, con una toolbar verticale da
58 px a sinistra e un solo pannello contestuale a destra.

- **Toolbar sinistra:** selezione (predefinita), testo, campo dinamico, rettangolo,
  linea, immagine, QR/Code128 e panoramica. Ogni icona ha un tooltip. Il clic sugli
  strumenti di inserimento aggiunge al centro; il trascinamento inserisce alle
  coordinate del rilascio. QR/Code128 apre una scelta temporanea.
- **Pannelli temporanei:** cartella = modelli; ingranaggio = documento e
  visualizzazione; dati = lavorazioni e anteprima; stampante = impostazioni PDF.
  Le funzionalità della versione precedente sono conservate qui.
- **Barra superiore:** nome, stato modifiche, undo/redo, nuovo, importazione JSON,
  salvataggio personale, esportazione JSON, modelli e PDF. La toolbar scorre
  orizzontalmente se la finestra è stretta; il pannello destro si può nascondere.
- **Barra sopra il canvas:** font, dimensione, allineamento, grassetto/corsivo e
  colore per il testo; riempimento/bordo per forme; dimensioni e sostituzione per
  immagini. Senza selezione mostra dimensioni etichetta, griglia e documento/dati.
  Le opzioni meno frequenti restano nell'ispettore e non occupano sempre lo schermo.
- **Pannello destro:** due schede alternative Proprietà e Livelli. Le proprietà
  hanno sezioni richiudibili: Trasformazione, Contenuto, Dati dinamici, Aspetto,
  Avanzate. All'inizio sono aperte soltanto Trasformazione e Contenuto.
- **Livelli:** selezione semplice/multipla, visibilità, blocco, rinomina e ordine.
  I comandi comuni rimangono sopra la lista; scorre soltanto l'elenco degli elementi.
  Allineamenti, distribuzione X/Y e gruppi si trovano in Organizza selezione.

### Selezione, movimento e resize

Il foglio usa **un solo rilevatore di gesti**. Testi, aree vuote dei rettangoli,
linee sottili, immagini e codici vengono individuati dalle coordinate del modello
in ordine di sovrapposizione. Gli overlay e le maniglie sono solo rappresentazioni
visive; non competono tra loro per gli eventi. Elementi nascosti esclusi dal test;
elementi bloccati selezionabili, con trasformazioni e contenuto disabilitati.

Un clic seleziona e sincronizza proprietà/livelli; un clic sul foglio vuoto o
sullo sfondo deseleziona. Il drag può iniziare su un elemento non selezionato.
Le maniglie da 22 px ridimensionano larghezza, altezza o entrambe; il font non
cambia. La maniglia più vicina prevale se le aree si sovrappongono. Ogni gesto
completato crea un solo undo; un gesto annullato ripristina lo stato iniziale.

L'interazione distingue Idle, Selecting, Dragging, Resizing, Panning e EditingText.
L'annullamento del riconoscitore pan di Flet dopo un clic non annulla la selezione.
Il lavoro durante il drag è limitato agli oggetti mossi e agli overlay del foglio,
senza ricostruire tutta la pagina. Il doppio clic su testo libero apre una piccola
finestra di modifica; i campi dinamici restano modificabili dall'ispettore.

Coordinate e dimensioni sono in mm, con modifica numerica esatta e snap opzionale
a passi di 0,5 mm durante i gesti. I separatori conservano le altezze sottili.
Righelli ogni 5 mm, griglia visiva ogni 1 mm, guide magnetiche e margini configurabili.
La lista dei font PDF rimane Helvetica, Times-Roman e Courier con varianti.

### Vista e scorciatoie

Lo zoom è centrato sul foglio; **Adatta** ripristina la vista, **100%** ripristina
la scala base, i pulsanti +/− e il menu cambiano soltanto la visualizzazione.
Il valore percentuale rispecchia anche lo zoom calcolato da Adatta. Lo strumento
mano sposta la vista trascinandola, anche sopra il foglio, senza modificare il JSON.
Con proporzioni attive, le immagini mantengono il rapporto durante resize e
modifica numerica di larghezza/altezza.

Con il focus sul canvas:

- Esc: deseleziona o annulla drag/resize/panoramica in corso.
- Delete / Backspace: elimina l'elemento principale sbloccato.
- Cmd/Ctrl+Z e Cmd/Ctrl+Shift+Z: annulla e ripristina.
- Cmd/Ctrl+D: duplica; Cmd/Ctrl+S: salva nella libreria personale.
- Frecce: 0,5 mm; Shift+frecce: 5 mm.

Entrando in un input o in un dialogo le scorciatoie dell'editor vengono sospese:
i tasti restano disponibili per scrivere e per l'undo nativo del campo. Cliccare
nuovamente sul foglio per tornare alle scorciatoie dell'editor. Copia/incolla usa
la clipboard interna dai pulsanti Livelli. Il resize collettivo dei gruppi resta
escluso; il gruppo mantiene le distanze durante il movimento.

### Sfondo dell'etichetta

L'icona **Sfondo etichetta** nella toolbar sinistra apre il caricamento PNG/JPEG
(fino a 1,4 MB, massimo 16 megapixel). Per 57 × 31 mm si consigliano almeno
674 × 366 pixel, corrispondenti a circa 300 dpi. PNG è preferibile per grafiche,
cornici e loghi; JPEG è disponibile per immagini fotografiche.

Opzioni: Riempi con ritaglio centrale, Intera immagine con bordi bianchi, Estendi
con deformazione, opacità da 0 a 100% (Invio per applicare), mostra/stampa e rimuovi.
Lo sfondo è una proprietà del documento: non è selezionabile, non intercetta i clic
e resta sotto tutti gli elementi. Le modifiche supportano undo/redo. È incorporato
in base64 nel JSON e non richiede file esterni. Il caricamento viene rifiutato se il
modello risultante supera il limite di importazione di 2 MB.

Editor e PDF usano la stessa immagine preparata a 300 dpi, con dimensione raster
limitata a 16 megapixel per i formati maggiori. Trasparenza e opacità vengono
composte sul bianco della carta. Lo sfondo viene ripetuto su ogni etichetta anche
nei fogli A4. Una calibrazione che porti lo sfondo fuori dal supporto viene rifiutata.

I modelli precedenti restano leggibili (`background` omesso o `null`). I modelli
con sfondo richiedono la versione 0.6.4 o successiva: le versioni precedenti non
conoscono la nuova proprietà.

### Immagini e codici

PNG/JPEG fino a 1,4 MB vengono incorporati in base64 nel JSON: nessun URL o percorso
esterno viene caricato dal renderer. QR e Code128 accettano testo o `{{campo}}`;
il valore predefinito è `{{numero_lotto}}`. Premere Invio per applicare il testo
del codice. QR conserva il rapporto; Code128 è vettoriale nel PDF. Verificare la
scansione sul supporto e sulla stampante reali. Il software non certifica la
leggibilità ottica dei codici. Nessuna dipendenza aggiuntiva per queste funzioni.

## Modelli e persistenza

I modelli vengono scoperti automaticamente leggendo i file `.json` e `.JSON`:

- Inclusi: cartella `src/labgale_labels/templates/builtins` nell'installazione
  di sviluppo (nelle distribuzioni, la corrispondente risorsa del pacchetto).
- Personali: `~/Library/Application Support/LabGale Labels/templates` su macOS.

Non esiste più un elenco di nomi file da aggiornare nel codice. La finestra
**Modelli** mostra il nome letto dal JSON, dimensioni, categoria e nome file.
La ricerca filtra per nome, categoria o file. Aprire la finestra o premere
**Aggiorna cartelle** rilegge i file senza riavviare l'app. I percorsi sono mostrati
nella finestra stessa. La scansione riguarda i file direttamente nella cartella,
non le sottocartelle. Il clic su un modello lo carica e chiude la selezione;
resta la conferma se ci sono modifiche non salvate.

I file illeggibili o non compatibili vengono segnalati con il nome del file e
il motivo. Non impediscono di usare gli altri modelli. I modelli con ID uguali
in file diversi rimangono visibili separatamente: il file identifica la voce.
Per modelli personali che devono sopravvivere agli aggiornamenti del pacchetto,
usare la cartella personale o Salva nei miei modelli.

I modelli di sistema non vengono sovrascritti. **Salva nei miei modelli** crea un
modello personale con nuovo ID; le modifiche successive aggiornano quello aperto.
Rinomina, duplica ed elimina sono disponibili in libreria; l'eliminazione richiede
conferma. I salvataggi sono atomici. JSON conserva descrizione, categoria, date UTC
di creazione/modifica, margine, profilo stampa, gruppi, asset e stili.

Libreria macOS: `~/Library/Application Support/LabGale Labels/templates`.
I vecchi file della libreria e gli esempi schema 1 restano leggibili. I campi
aggiunti hanno default compatibili; lettori esterni precedenti con `extra=forbid`
potrebbero rifiutare i nuovi JSON. Il salvataggio non incorpora i valori reali di
anteprima o i dati personali della lavorazione. I testi digitati manualmente nel
modello rimangono invece contenuto del modello.

Categorie: magistrale, officinale, capsule, creme e gel, soluzioni, liquidi,
contenitori, personalizzato. Cambiare categoria non aggiunge o rimuove campi.
Prima di sostituire il documento, l'editor chiede conferma per modifiche non salvate.

## Modelli 57 × 31 mm

Disponibili: capsule originale, magistrale NBP, officinale NBP e istruzioni
aggiuntive. Il primo mantiene la disposizione originale dell'esempio 363-2026;
paziente, medico e dati preparazione restano dinamici, senza identità reali.

I due modelli NBP principali richiamano l'etichetta istruzioni: questa va compilata
e fornita insieme alla principale. La corrispondenza del riferimento documentale
va verificata dal farmacista. Base di riferimento: NBP fornite, §9.2, pagina 1422.
Questi modelli non costituiscono una certificazione di conformità normativa.

`composizioneEtichetta` sul foglio o sulla procedura è la composizione destinata
all'etichetta e verificata dal farmacista: denominazioni comuni, quantità degli
attivi con riferimento (per capsula, per 100 g…), eccipienti; per iniettabili
composizione completa. Non viene ricavata dalla massa di una specialità commerciale.
`titoloMonografia` alimenta esplicitamente il modello officinale.

Il campo storico `composizione_per_unita` divide materiePrime e specialita per
numeroUnita solo per CAPSULE. Rappresenta masse dei componenti impiegati, non una
conversione automatica della massa della specialità in dose di principio attivo.
Gli altri tipi di preparazione non applicano questa divisione. Il campo
`composizione` riunisce entrambe le collezioni; contenitori esclusi.

Date e prezzo non vengono inventati. `prezzoMagistrale` vuoto resta vuoto.
Controllare arrotondamenti, avvertenze specifiche e leggibilità con una stampa
fisica a dimensioni effettive, soprattutto sui testi da 5 pt.

## Progettazione, anteprima e dati

Il selettore **Anteprima dati** mostra valori dimostrativi o della lavorazione
scelta senza modificare il template. La modalità anteprima disabilita i gesti e
le proprietà degli elementi. **Dati dimostrativi** rimuove dalla vista i valori
reali. Il pannello di controllo segnala overflow; con dati reali segnala anche
valori richiesti mancanti. L'esportazione con dati reali applica gli stessi controlli.

Sono supportati nomi storici (`paziente`, `numero_lotto`…) e alias strutturati
(`ricetta.paziente`, `preparazione.numero_progressivo`, `farmacia.nome`…). Il
selettore campi li elenca. I token ammettono solo nomi registrati, mai espressioni
Python. Paziente ove non indicato e prezzo sono opzionali; gli altri dati dinamici
non risolti bloccano l'esportazione operativa. I controlli dati sono separati dal
renderer e identificati da `RULESET_VERSION` in `core/data_validation.py`.

### Integrazione con LabGale (dependency injection)

Il pulsante **Seleziona lavorazione** si abilita solo con un adapter fornito
dall'applicazione ospitante. Nessun client alternativo o ricerca automatica delle
credenziali. Esempio da eseguire nell'ambiente del gestionale:

```python
from labgale_labels.database.connection import MongoConnection
from labgale_labels.database.labgale_adapter import LabGaleReadAdapter
from labgale_labels.ui.app import run

connection = MongoConnection.from_labgale()  # database.client.get_local_client()
adapter = LabGaleReadAdapter(
    connection.database(),
    farmacia_id="ID_FARMACIA",  # stringa reale fornita dall'host
    pharmacy={"nome": "Nome farmacia", "indirizzo": "Indirizzo", "telefono": "Telefono"},
)
run(adapter=adapter)
```

Per una pagina Flet già esistente: `LabelsEditor(page, adapter=adapter)`.
L'adapter legge `Laboratorio.foglioLavorazione` e `procedure`, sempre con
farmaciaId stringa; cerca proceduraId e usa proceduraCodice come fallback. Non
scrive record operativi, non esegue migrazioni e non chiude il client dell'host.
Le letture UI avvengono fuori dal thread dell'interfaccia. La libreria UI è locale;
il repository MongoDB Labels esistente è separato e non viene usato automaticamente.

## PDF e stampa

Nel pannello Stampa (icona stampante a sinistra) configurare supporto etichetta o A4, copie (1–500), margine A4,
spazi X/Y e calibrazione X/Y. Le impostazioni sono salvate nel JSON del modello.
A4 usa una griglia regolare da sinistra in alto e genera altre pagine se necessario.
Gli offset sono positivi verso destra/in basso; contenuti fuori supporto bloccano
il PDF. Per termiche il PDF mantiene esattamente le dimensioni dell'etichetta.

**Anteprima PDF** esporta il file con i dati attualmente selezionati: aprirlo nel
lettore PDF, scegliere stampante e **100% / dimensioni effettive**. Non vengono
inviati lavori automaticamente. Altezza, larghezza delle parole e ritorni a capo
vengono verificati con la stessa impaginazione usata dal renderer. Un testo troppo
lungo blocca l'esportazione. Il canvas Flet usa la medesima divisione in righe in
anteprima; la resa dei glifi può differire dal PDF per font disponibili sul sistema.
Il PDF resta il riferimento per la verifica tipografica e fisica.

## Limiti dichiarati

- Non implementati: invio diretto alla stampante, ZPL (solo contratto del renderer),
  rotazione, font personalizzati incorporati, resize collettivo dei gruppi,
  selezione rettangolare e zoom con rotella. Sono disponibili controlli zoom dedicati.
- Non sono predisposti modelli farmaceutici specifici per tutte le categorie:
  le categorie nuove organizzano i modelli personali.
- Nessuna verifica automatica di dosaggi, stabilità, validità delle date, correttezza
  qualitativa della composizione o avvenuta consegna dell'etichetta aggiuntiva.
  Il farmacista resta responsabile della verifica farmaceutica.
- Il collegamento all'istanza reale del gestionale richiede adapter e farmaciaId
  dell'host. Non è stato eseguito accesso al database operativo durante lo sviluppo.
- La stampa fisica e la scansione dei codici richiedono prove sull'hardware scelto.

## Architettura e changelog

Core: documenti, geometria, binding, layout testo e controlli indipendenti da Flet
ed accesso MongoDB. UI: eventi e controlli Flet. Templates: risorse integrate e
libreria atomica. Database: adapter e connessione iniettata. Printing: servizio PDF
con profili e contratto per backend futuri.

0.6.5 elimina il registro statico dei modelli e introduce scoperta automatica,
ricerca, aggiornamento cartelle e segnalazione degli errori dei singoli file.

0.6.4 aggiunge sfondi PNG/JPEG incorporati, adattamento, opacità e visibilità,
persistenza JSON, undo/redo e stampa coerente su etichetta singola o A4.

0.6.3 separa i gesti multi-dito del trackpad dai gesti che modificano gli elementi:
TRACKPAD è escluso dai riconoscitori del foglio. Scorrimento e pan del trackpad
spostano soltanto la vista, conservando selezione, testo in modifica e cronologia.
Il clic/drag premuto del trackpad, riportato come mouse, resta disponibile.
Aggiunti test su tipo dispositivo, scorrimento e protezione dei drag in corso;
la riproduzione del gesto fisico sul trackpad macOS resta da verificare sul dispositivo.

0.6.2 corregge la protezione del focus per gli input annidati nelle sezioni
richiudibili. Backspace e Delete durante la scrittura restano nel campo di testo.
Le modifiche vengono mantenute anche se il clic sul canvas rimuove l'input prima
dell'evento blur; una sessione di scrittura produce un'unica modifica annullabile.
Verificata nell'interfaccia la sequenza Prova ABC → Backspace → Prova AB e il
mantenimento del testo sul canvas dopo deselezione, senza eliminare l'elemento.

0.6.1 corregge la selezione multipla dopo cancellazione e redo, ignora eventi
accodati dai livelli eliminati e libera tutti i riconoscitori del foglio durante
la panoramica. Una panoramica manuale disattiva l'adattamento automatico finché
non viene premuto Adatta. Verificati nel browser Flet Backspace, seconda pressione,
undo e trascinamento della vista iniziato sopra l'etichetta.

0.6.0 riorganizza l’interfaccia, centralizza gli hit-test e i gesti del canvas,
corregge il conflitto tap/pan-cancel, aggiunge panoramica e scorciatoie con protezione
degli input. Le prove includono interazione reale nel browser Flet 1.1.3 e la suite
di regressione (129 test), lint e formattazione; la prova su desktop nativo e
stampante fisica resta da eseguire.

0.5.0 aggiunge maniglie per asse, geometria precisa, libreria CRUD, metadati, griglia,
righelli, guide, anteprima, adapter UI, alias strutturati, profili A4/calibrazione,
controlli dati e parole lunghe, gruppi, allineamenti, immagini, QR e Code128.
0.4.0 introduceva il modello capsule, gesture ancorate all'origine e overflow PDF.


## Integrazione con LabGale (protocollo 1)

Il gestionale prepara un `LabelJob` usando il suo `EtichetteComposer` e avvia
Labels come processo separato con `--job-stdin`. Il JSON passa in una pipe anonima:
non viene scritto su disco né inserito negli argomenti del processo. Il contratto
in `labgale_labels.integration.contract` importa soltanto la libreria standard.
`LabelJob.schema_version` identifica il protocollo, non la versione dell'una o
dell'altra applicazione. Questa release supporta il protocollo 1. Le applicazioni
possono quindi avere versioni indipendenti finché entrambe supportano lo stesso
protocollo. L'avvio riconosce sia la conferma legacy del protocollo 1 sia quella
correlata a versione e ID del job.

I nuovi modelli **LabGale · magistrale/officinale · flusso 57 × 31** impaginano
il contenuto completo a 6 pt con farmacia, progressivo e parti numerate.
In **Dati / anteprima** si scelgono variante e parte da visualizzare; il PDF
comprende tutto il lavoro e le copie ricevute. La voce Copie nelle impostazioni
moltiplica le copie del gestionale. Il testo per unità resta quello del composer.

I modelli operativi devono contenere i tre campi dinamici `job_intestazione`,
`job_contenuto`, `job_parte`; il contenuto deve comparire una sola volta.
I vecchi modelli restano utilizzabili autonomamente. Non vengono convertiti
silenziosamente, perché potrebbero omettere dati del lavoro. Per personalizzare
il nuovo flusso partire da uno dei due modelli LabGale, anche aggiungendo uno sfondo.

Il PDF si stampa dal lettore al 100%; invio diretto alla stampante e ZPL restano
fuori da questa versione. Il renderer precedente del gestionale è conservato.

Distribuzione: `python scripts/build_companion.py --wheel-only` crea il pacchetto
condiviso; `--output-dir` e `--wheel-dir` consentono di produrre rispettivamente
il bundle nativo e la wheel in directory di staging separate. Senza
`--wheel-only` viene creato il bundle desktop tramite `flet build` nell'ambiente
Labels (installare prima l'extra `.[build]`). LabGale
coordina i bundle con il proprio installer; su macOS e Linux
sono inoltre creati archivi standalone di Labels per gli aggiornamenti indipendenti.
Su Windows lo ZIP standalone si può estrarre nella cartella LabGale Labels di
Program Files. Le build native richiedono build e collaudo su ciascun sistema operativo.
La guida completa è in `docs/INTEGRAZIONE_LABGALE.md`.


### Etichetta unica modificabile (0.7.1)

Con «Etichetta unica», LabGale trasferisce il proprio piano grafico risolto,
compreso il profilo Automatico/Standard/Compatto/Ridotto. Labels mantiene quel
layout 57 × 31 e apre subito i testi liberi nell'editor. Si modificano contenuto,
font e geometria senza cambiare il foglio originale; il PDF usa le modifiche.
Non sono richiesti i tre campi del modello di flusso in questa modalità.
Anche un lavoro troppo lungo può essere aperto per correggerlo, con controlli
sull'overflow al momento dell'esportazione. I template salvati non conservano
il testo della lavorazione. Dettagli: `docs/ETICHETTA_UNICA_MODIFICABILE.md`.


## Selezione multipla e unione dei testi

Nei **Livelli** spuntare i campi da modificare. Dimensione, famiglia del font,
colore, allineamento, grassetto e corsivo si applicano insieme a tutti i testi
selezionati e sbloccati, dalla barra superiore o da **Proprietà → Aspetto comune**.
I campi bloccati e gli elementi che non sono testo restano invariati. Se le
formattazioni differiscono, il pannello lo indica e mostra i valori del testo
principale selezionato.

**Unisci testi** è disponibile nei Livelli, nella barra e nelle Proprietà quando
sono selezionati almeno due testi visibili e sbloccati. Crea un unico campo
modificabile: ordine dall'alto verso il basso e, a parità di altezza, da sinistra
a destra; una riga per ogni campo, con lo stile del primo testo. Mantiene anche
i riferimenti dinamici, senza trasformare i valori della lavorazione in testo
permanente del template. Il riquadro si adatta entro i limiti della pagina;
il testo eccedente resta completo e viene segnalato dai controlli di overflow.

Ogni modifica comune o unione occupa un solo passo di annulla/ripristina.

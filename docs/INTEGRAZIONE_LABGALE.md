# Integrazione LabGale → LabGale Labels 0.7.2

Data verifica: 11 novembre 2026. Python 3.14, Flet 1.1.3.

> Aggiornamento 0.7.1: con «Etichetta unica» il gestionale trasferisce ora il
> proprio layout risolto e Labels lo apre come documento modificabile.
> Le limitazioni sui modelli di flusso descritte sotto riguardano il percorso
> senza layout importato. Vedere `ETICHETTA_UNICA_MODIFICABILE.md` per il nuovo flusso.
> Aggiornamento 0.7.2: il protocollo è indipendente dalle versioni delle app;
> la conferma del job può includere schema e ID correlato.


## Uso

Nel foglio di lavorazione aprire **Etichetta → Apri in Labels**. Nella schermata
Etichette usare **Apri in Labels** oppure **Apri batch in Labels**.
Il gestionale rimane utilizzabile. In Labels, **Dati / anteprima** permette di
scegliere la variante e scorrere le parti. **Anteprima PDF** esporta tutto il
lavoro, comprese le copie richieste dal gestionale. Stampare il PDF dal lettore
al **100% / dimensioni effettive**.

Le copie nelle impostazioni di Labels sono un moltiplicatore aggiuntivo:
3 pezzi dal gestionale × 2 copie in Labels = 6 serie complete di etichette.
Ogni serie mantiene insieme tutte le parti, nell'ordine 1/N … N/N.

Il PDF precedente resta disponibile tramite **PDF compatibilità** e
**Batch PDF compatibilità**. Standard/Compatto/Ridotto si riferiscono al vecchio
renderer; in Labels si sceglie un modello grafico dalla sua libreria.

## Architettura effettiva

```
Sessione farmacia autorizzata
  → EtichetteManager / EtichetteComposer esistenti
  → validazione esistente
  → LabelJob schema 1
  → pipe anonima stdin del processo separato
  → validazione del contratto e apertura editor
  → conferma di apertura su stdout (protocollo e ID job)
  → anteprima / impaginazione / PDF
```

Il contratto condiviso è `labgale_labels.integration.contract` nel pacchetto
Labels. Importa esclusivamente la libreria standard, senza Flet o MongoDB.
Non esistono due implementazioni del contratto. Il gestionale lo importa soltanto
quando serve il nuovo flusso: l'assenza del pacchetto non interrompe il PDF legacy.

Il job contiene UUID, schema, creazione/scadenza, opzione etichetta unica,
eventuale ID di modello e lista di varianti. Ogni variante contiene categoria,
copie e un insieme chiuso di stringhe normalizzate: farmacia, preparazione,
composizione, prezzo, date, uso, avvertenze ed eventuali medico/paziente/veterinaria.
Non contiene documenti MongoDB, credenziali, URI, comandi o percorsi di file.
`schema_version` identifica il protocollo, non la versione applicativa.
Attualmente è supportato solo il protocollo 1: uno schema sconosciuto viene
rifiutato, mentre il PDF legacy resta disponibile. Le app possono essere
aggiornate separatamente finché supportano lo stesso schema.

| Gestionale | Labels | Compatibilità |
|---|---|---|
| 1.0.x | 0.7.1 | Protocollo 1; conferma legacy accettata |
| 1.0.x | 0.7.2 | Protocollo 1; conferma correlata a versione e ID job |
| Qualsiasi versione | Protocollo diverso da 1 | Rifiutato; resta disponibile il PDF legacy |

La composizione conserva le quantità già calcolate dal composer, comprese quelle
per unità; la base quantitativa viene indicata esplicitamente. Le specialità,
le descrizioni personalizzate, i prezzi per contenitore e le copie non vengono
ricalcolati in Labels. Il prezzo è la stringa prodotta dalla tariffazione attuale.
Il batch riutilizza la deduplicazione del manager.

## Sicurezza del trasporto

- Nessun file JSON di lavorazione: la pipe è creata dal sistema operativo e
  fornita direttamente al figlio, senza un nome pubblico o una porta di ascolto.
- Gli argomenti contengono soltanto `--job-stdin`, senza dati sanitari.
- Le variabili d'ambiente del figlio seguono una lista ammessa di percorsi di
  sistema e lingua. Credenziali, token e impostazioni del server Flet del
  gestionale non vengono ereditati.
- Il destinatario verifica schema, tipi, campi ammessi, limiti, date, dati
  indispensabili e scadenza; rifiuta anche chiavi JSON duplicate.
- L'acknowledgement moderno include protocollo e ID job; resta supportato l'ack
  legacy per le release Labels precedenti compatibili con il protocollo 1.
- La conferma significa che l'editor è stato aperto, non che il PDF sia stato
  salvato o inviato alla stampante.
- Limiti: 4 MiB, 500 varianti, massimo 500 copie per variante e 5.000 copie nel job.
  Ulteriore limite di 20.000 etichette effettive dopo impaginazione/moltiplicazione.
- Validità predefinita di 5 minuti per la consegna; non scade il lavoro già aperto.
- Timeout ricezione di 15 secondi; il launcher attende l'apertura per 20 secondi.
  Se fallisce termina il figlio e chiude le pipe; il gestionale resta disponibile.
- Gli errori distinguono companion assente, avvio fallito, job rifiutato,
  incompatibilità e conferma scaduta. Il log correla gli eventi tramite ID job,
  senza registrare i valori sanitari; un timeout non avvia automaticamente una
  seconda stampa e chiede di verificare la finestra prima di riprovare.
- Non vengono salvati automaticamente job, pazienti o lavorazioni nella libreria.
  I template mantengono i riferimenti dinamici, non i valori ricevuti.
- I log del processo figlio non vengono archiviati dal launcher; gli errori di
  trasporto mostrati all'utente non riportano il contenuto JSON.

Come per qualsiasi programma che visualizza dati, questo non protegge da un
utente amministratore o da un processo che può ispezionare la memoria dello
stesso account. I PDF esportati volontariamente contengono i dati dell'etichetta.

Il processo non apre una seconda connessione MongoDB. Nessuna collezione operativa
è stata modificata durante sviluppo e test. Il normale salvataggio del foglio,
già previsto dal gestionale prima della stampa, resta parte del suo flusso.

## Modelli e impaginazione

Sono inclusi due nuovi modelli **LabGale · magistrale/officinale · flusso 57 × 31**.
I tre campi richiesti per un modello operativo sono:

| Campo | Funzione |
|---|---|
| `job_intestazione` | Farmacia e numero progressivo ripetuti su ogni parte |
| `job_contenuto` | Contenuto normalizzato completo, suddiviso senza eliminazioni |
| `job_parte` | Numerazione Parte 1/N, 2/N, ecc. |

Il campo di flusso compare una sola volta; carattere minimo 6 pt. L'impaginatore
usa la stessa misura tipografica ReportLab del rendering. Non rimpicciolisce il
testo. Parole che non entrano, intestazioni troppo lunghe o altri campi non
suddivisibili in overflow bloccano il PDF. L'opzione **Etichetta unica** blocca
l'esportazione se serve più di una parte.

L'anteprima usa le stesse parti pianificate per il PDF. Sfondo, dimensioni e
profilo termico/A4 continuano a usare i servizi esistenti. Le varianti miste nel
batch usano il modello scelto per tutto il lavoro.

Per personalizzare partire da uno dei due modelli di flusso. I vecchi modelli
magistrale/officinale e i JSON dell'utente restano disponibili nella modalità
autonoma; per il job richiedono i tre campi sopra. Un modello non compatibile
viene segnalato e non produce un PDF apparentemente completo. Non è stata
implementata una conversione automatica di qualsiasi modello arbitrario.

## Modifiche nei repository

### LabGale Labels

- Versione Labels 0.7.2; modalità autonoma mantenuta. Versione app e protocollo
  hanno cicli indipendenti.
- `integration/contract.py`: contratto condiviso e validazione.
- `integration/transport.py`: ricezione tramite pipe, timeout e supporto degli
  handle ereditati nelle applicazioni grafiche Windows.
- `main.py`: opzione `--job-stdin`; conferma correlata a schema e ID job dopo
  la creazione dell'editor, con acknowledgement legacy per gestionali precedenti.
- `ui/app.py`: apertura dati effettivi, selezione varianti/parti, anteprima e
  esportazione dell'intero job; cache del piano per evitare calcoli ripetuti.
- `printing/job_service.py`: piano multiparte e rendering di batch/copie su
  etichette singole o A4, con validazione prima di creare il PDF.
- Registro campi esteso e due nuovi JSON di flusso; template utente preservati.
- `src/desktop_main.py`, `scripts/build_companion.py`: ingresso per distribuzione
  desktop e creazione del wheel condiviso.
- Test, README e questa guida aggiornati.

### Gestionale LabGale

- `etichette/labels_bridge.py`: mapping dell'output del composer al contratto;
  verifica farmacia della sessione prima della composizione.
- `etichette/manager.py`: nuovo metodo `crea_label_job`.
- `services/labels_launcher.py`: individuazione, processo indipendente,
  conferma di apertura, timeout, ambiente limitato e deduplicazione lavori aperti.
- Due punti di accesso Flet collegati con operazioni eseguite fuori dalla UI.
- Vecchi handler e renderer conservati, con pulsanti di compatibilità espliciti.
- Configurazione Flet macOS/Windows/Linux per includere il pacchetto condiviso
  dalla wheel locale di release.
- Test di integrazione senza database operativo.

## Avvio in sviluppo

Tenere i due repository affiancati, come nella sistemazione attuale. Una volta:

```bash
cd labgale-labels
.venv/bin/python -m pip install -e '.[dev]'
cd ../gestionale_laboratorio_galenico
.venv/bin/python -m pip install -e ../labgale-labels
```

Nel gestionale questa installazione editable è già stata eseguita. Avviare il
gestionale con il comando abituale:

```bash
cd gestionale_laboratorio_galenico
.venv/bin/python main.py
```

Labels autonomo:

```bash
cd labgale-labels
.venv/bin/python -m labgale_labels.main
```

Su Windows usare `.venv\Scripts\python.exe` al posto di `.venv/bin/python`.
Il resolver riconosce l'ambiente di Labels nell'installazione editable; non sono
stati inseriti percorsi assoluti di questo Mac nel codice di produzione.

## Individuazione e distribuzione

Ordine di ricerca: `LABGALE_LABELS_EXECUTABLE` esplicito, posizione nativa della
piattaforma, comando `labgale-labels` nel PATH (prioritario su Linux per gli
aggiornamenti indipendenti), companion accanto all'app e infine interprete/ambiente
di sviluppo soltanto fuori dalle applicazioni distribuite o embedded.

Posizioni native previste:

- macOS: `/Applications/LabGale Labels.app` oppure `~/Applications/LabGale Labels.app`,
  eseguibile interno `Contents/MacOS/LabGale Labels`.
- Windows: `LabGale Labels/labgale-labels.exe` accanto al gestionale, in
  `%PROGRAMFILES%` o in `%LOCALAPPDATA%/Programs`.
- Linux: bundle completo in `labels/` accanto al gestionale; un collegamento nel
  `PATH` all'eseguibile di un bundle standalone prevale sul companion incluso.
- Percorsi personalizzati: `LABGALE_LABELS_EXECUTABLE` contiene un percorso singolo,
  senza argomenti aggiuntivi. I percorsi con spazi sono gestiti senza shell.

Creazione pacchetto condiviso, già verificata:

```bash
cd labgale-labels
.venv/bin/python scripts/build_companion.py --wheel-only
```

Per costruire il programma complementare sul sistema di destinazione:

```bash
.venv/bin/python -m pip install -e '.[build]'
.venv/bin/python scripts/build_companion.py \
  --output-dir ../gestionale_laboratorio_galenico/build/labels \
  --wheel-dir ../gestionale_laboratorio_galenico/build/labels_wheels
```

Lo script usa `flet build`: produce un bundle autonomo con runtime Python e
Flutter. Su macOS crea **LabGale Labels.app**; su Windows e Linux produce una
cartella completa da conservare insieme all'eseguibile.
Non richiede l'interprete di sviluppo nel computer della farmacia.
La compilazione avviene in una cartella temporanea isolata; eventuali artefatti
già presenti nella cartella di destinazione non vengono sovrascritti.

Le build del gestionale creano prima la wheel Labels nello staging indicato da
`--wheel-dir` e impostano `PIP_FIND_LINKS`;
non usano `dev_packages` né incorporano percorsi del computer di build. Se
necessario, `LABGALE_LABELS_PYTHON` indica l'ambiente di build del companion.

La distribuzione coordinata mantiene due app e due processi. macOS crea un DMG con
entrambe le app; Windows estende l'installer NSIS esistente, mantenendo le opzioni
client/offline; Linux include il bundle companion nel tar.gz e nell'AppImage
opzionale senza installare file fuori dal bundle. Ogni piattaforma genera inoltre
un artefatto standalone Labels per gli aggiornamenti indipendenti; su Linux si
può aggiungere al `PATH` utente un collegamento al suo eseguibile.

LabGale continua a funzionare senza Labels; in caso di errore mantiene esplicito il
PDF legacy. Un esito ambiguo non avvia automaticamente una seconda stampa. L'installer
coordinato aggiorna entrambe le versioni, mentre l'artefatto standalone aggiorna
Labels separatamente finché il protocollo 1 è supportato da entrambe le app.

## Verifiche eseguite

| Verifica | Esito |
|---|---|
| Suite completa Labels 0.7.2 | 170 superati |
| Test integrazione LabGale | 21 superati |
| Integrazione e regressioni etichette legacy | 46 superati; 3 fallimenti noti |
| Ruff check su Labels e launcher/test di integrazione | Superato |
| Sintassi shell e compilazione Python | Superate |
| Build nativa macOS/Windows/Linux e installer puliti | Non eseguite in questa verifica |

I tre fallimenti noti riguardano il controllo delle diciture speciali
pericolo/doping/stupefacente in `test_etichette_validation.py`; il task non ha
modificato `etichette/validation.py`. I test di integrazione usano dati dimostrativi
e mock, senza database operativo o dati personali reali.

Comandi riproducibili:

```bash
# Nel repository Labels
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check src tests scripts

# Nel gestionale
.venv/bin/python -m pytest -q tests/test_labels_integration.py
.venv/bin/python -m pytest -q tests/test_labels_integration.py tests/test_etichette_validation.py tests/test_etichette_miglioramenti.py tests/test_etichette_numero_interno.py
```

## Limiti prima di sostituire definitivamente il percorso precedente

- Modelli operativi con contratto di flusso richiesti; conversione automatica di
  qualsiasi vecchio JSON non implementata.
- Nessun invio diretto a stampante o ZPL: si esporta e stampa il PDF dal lettore.
- Font PDF attuali senza supporto Unicode generale: il job viene bloccato se
  contiene caratteri non rappresentabili, evitando sostituzioni silenziose.
- Un modello comune per tutte le varianti del batch; nessuna scelta individuale
  del modello per ogni contenitore nello stesso lavoro.
- Un secondo clic sullo stesso lavoro aperto evita un duplicato e mostra un
  messaggio; non porta automaticamente davanti la finestra già esistente.
- Nessun collaudo interattivo del gestionale su una lavorazione operativa:
  handler testati con dati sostitutivi, avvio nativo verificato con dati dimostrativi.
- Bundle/installer completi macOS/Windows, Intel e stampa fisica non collaudati.
- Tre test legacy delle diciture speciali restano da riconciliare con il codice.

Per questi motivi il vecchio motore resta disponibile: la migrazione non è stata
resa irreversibile e non viene dichiarata pronta per sostituirlo definitivamente.

## Collaudo coordinato 6B

La revisione pubblica `d2dfce4e982575afad27e3729774fd1df9c3ee58`
di Labels 0.7.2 è il riferimento Git del Gestionale 1.0.0. Sorgenti e
modelli coincidono con la revisione precedente `33d9250`. La wheel
include il file LICENSE e i metadati AGPL-3.0-only.

Con Python 3.14.7 sono passati 175 test nel checkout e in un ambiente
uv separato. Su macOS il client nativo Flet 1.1.3 ha ricevuto un job
dimostrativo dal launcher del Gestionale e ha esportato un PDF
57 × 31 mm coerente con il riferimento per testo, font e coordinate.
Verificati anche la rilettura di un modello locale sintetico e lo scope
del repository su MongoDB standalone effimero. Le prove su bundle
Windows e Linux e la stampa con dispositivo restano da collaudare.

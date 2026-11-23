# LabGale Labels 0.7.1 — Etichetta unica modificabile

Nel gestionale scegliere **Etichetta unica**, il profilo desiderato
(Automatico, Standard, Compatto o Ridotto), quindi **Apri in Labels**.
Chiudere le finestre precedenti di Labels e riavviare LabGale dopo l'aggiornamento.

Labels ora riceve l'impaginazione già risolta dal motore del gestionale:
57 × 31 mm, stesse righe, font, dimensioni, grassetti/corsivi, allineamenti,
separatori e piè di pagina. Non ricostruisce l'etichetta nel modello a parti.
La scelta del profilo viene trasferita da entrambi i punti di accesso.

L'editor si apre direttamente in modalità modifica. Cliccando una riga si possono
modificare il **testo**, il carattere, la posizione e le dimensioni; funzionano
selezione, spostamento, ridimensionamento, annulla e ripristina. Il testo ricevuto
è una copia di lavoro: non modifica la lavorazione o il prezzo nel database.
Il PDF usa le modifiche fatte nell'editor, senza rigenerare il contenuto originale.

Per varianti e batch, ogni variante conserva testi, geometria e cronologia delle
proprie modifiche; il PDF include le copie richieste e una pagina per etichetta.
La selezione del contenitore è nel pannello **Dati / anteprima**.

Se il contenuto eccede anche l'ultimo tentativo di forzatura del gestionale,
Labels lo apre comunque per consentire la correzione. Le righe restano presenti,
anche quando fuori pagina. Si possono selezionare dal pannello **Livelli** e
accorciare, eliminare o riposizionare. L'esportazione segnala contenuto fuori
etichetta o sovrapposto al piè di pagina: il controllo riguarda il PDF, non
impedisce di aprire e modificare il lavoro.

Il salvataggio nella libreria e l'esportazione di un **template** conservano la
struttura grafica senza i testi liberi della lavorazione (sostituiti con «Testo»).
Il lavoro aperto mantiene le modifiche e il PDF contiene il testo effettivo.
Non vengono salvati automaticamente pazienti o lavorazioni nei modelli.

## Verifiche

- 159 test Labels superati.
- 18 test dell'integrazione gestionale superati.
- Confronto dei PDF prima delle modifiche: stesso testo, font, dimensione e
  posizione di ogni carattere, nei quattro profili del gestionale.
- Verificate modifica del testo, annulla/ripristina, conservazione delle varianti,
  copie e PDF con il contenuto corretto nell'editor.
- Verificata apertura reale su macOS e modifica di una riga con dati dimostrativi.
- Nessun database operativo utilizzato nei test.
- Regressione sulle suite selezionate del gestionale: 43 superati e i tre
  fallimenti già segnalati sulle diciture speciali; validatore originale invariato.

La modalità senza **Etichetta unica** continua a usare i modelli a parti della
versione precedente. Il vecchio PDF di compatibilità rimane disponibile.
La vecchia versione distribuita di Labels deve essere aggiornata insieme al
ponte del gestionale, perché il lavoro può ora contenere il layout risolto.

# FantAgent

FantAgent raccoglie e normalizza dati calcistici per fantacalcio, Sorare,
scouting e previsione delle formazioni.

Il manuale completo di comandi, opzioni e combinazioni è disponibile in
[CLI_REFERENCE.md](CLI_REFERENCE.md).

Il ciclo previsionale giornaliero può essere installato con:

```bash
bash scripts/install_prediction_timer.sh
```

Lo sviluppo attuale usa Diretta.it come prima sorgente e PostgreSQL come
archivio. L'architettura è predisposta per aggiungere fonti indipendenti.

```text
CLI -> Service -> Collector -> Parser -> DTO -> Repository -> Database
```

## Requisiti

- Python 3.14+
- PostgreSQL
- Playwright con Chromium
- variabili database nel file `.env`

Installazione:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
python -m app.database.migrate
```

## Avvio rapido

```bash
# Raccolta delle partite
python fantagent.py collect Napoli --season 2026-2027

# Raccolta storica completa e riprendibile
python fantagent.py collect Napoli \
  --season 2025-2026 \
  --official-only \
  --scope club \
  --retries 2 \
  --delay 1

# Raccolta dello storico infortuni
python fantagent.py collect Napoli --injuries

# Analisi integrata
python fantagent.py analyze Napoli \
  --season 2026-2027 \
  --formation 4-3-3 \
  --save-prediction
```

## Comandi

```text
collect             aggiorna rosa, partite e infortuni
matches             mostra le osservazioni partita
summary             aggrega minuti e statistiche
ranking             calcola il ranking FantAgent
injuries            consulta lo storico infortuni
prune-injuries      limita lo storico alle stagioni mantenute
predict-starters    stima la probabilità di titolarità
depth-chart         genera le gerarchie per reparto
lineup              seleziona un probabile undici
analyze             produce l'analisi integrata
audit               controlla copertura e qualità dati
prediction-history  consulta gli snapshot del modello
doctor              verifica ambiente, database e migrazioni
evaluate-predictions valuta un run contro la formazione reale
evaluate-ready       valuta e salva automaticamente i run pronti
prediction-metrics   aggrega le metriche storiche delle previsioni
compare-models       confronta modelli sulle stesse partite
snapshot-ready       genera gli snapshot delle partite imminenti
prediction-cycle     esegue snapshot, valutazioni e metriche
prediction-cycle-history consulta le esecuzioni automatiche
data-freshness       verifica aggiornamento di rosa e infortuni
collect-sofascore    integra lineup/statistiche di una partita
collect-sofascore-team integra le ultime partite SofaScore
collect-sofascore-league aggiorna il delta SofaScore del campionato
sofascore-stats     mostra le statistiche individuali SofaScore
sofascore-matches   elenca partite, match ID e copertura SofaScore
web                 avvia la dashboard locale
fixtures             mostra le prossime partite salvate
roster-history       consulta entrate e uscite osservate nella rosa
reconcile-players     riconcilia record legacy e identità canoniche
tactical-roles        raccoglie e mostra i ruoli tattici FotMob
schedule-load         analizza recupero, calendario e rischio rotazione
validate-rotation     misura storicamente l'effetto del carico
availability          gestisce squalifiche e indisponibilità non mediche
suspensions           raccoglie i provvedimenti ufficiali Lega Serie A
collect-league        raccoglie tutte le squadre di un campionato
league-status         mostra avanzamento e copertura del campionato
```

Usare `python fantagent.py COMMAND --help` per tutte le opzioni.

La raccolta salva un checkpoint dopo ogni giocatore. Se un profilo
fallisce, gli altri continuano e il report finale indica quelli da
riprovare. È sufficiente rilanciare lo stesso comando: gli aggiornamenti
sono idempotenti e non duplicano partite o presenze.

Dopo la prima raccolta completa, gli aggiornamenti periodici possono partire
dall'ultima partita salvata per ogni giocatore:

```bash
python fantagent.py collect-league "Serie A" \
  --season 2026-2027 --full --incremental
```

## Separazione club e nazionale

I comandi che lavorano sulle partite accettano:

```bash
--scope club
--scope national
--scope all
```

Il valore predefinito è `club`, quindi le partite in nazionale non
contaminano ranking e probabilità del club.

## Stagioni e amichevoli

La stagione usa il formato `YYYY-YYYY`. Le amichevoli di luglio e agosto
vengono attribuite alla nuova stagione calcistica:

```bash
python fantagent.py collect Napoli \
  --season 2026-2027 \
  --friendlies-only
```

## Probabilità di titolarità

Il modello corrente (`starter_probability_v1.3`) è euristico e
trasparente. Combina:

- titolarità nelle ultime 5;
- titolarità nelle ultime 10;
- presenza nelle ultime 10;
- minuti nelle ultime 10;
- disponibilità corrente.

Per un nuovo acquisto, il campione della nuova stagione viene completato
con le partite più recenti disputate nella squadra precedente. Probabilità
e confidenza ricevono una penalizzazione temporanea, che diminuisce quando
il giocatore accumula partite con la nuova squadra. I calciatori non più
presenti nella rosa attiva restano nello storico ma sono esclusi dalle
previsioni e dalle probabili formazioni.

Le ultime quattro osservazioni hanno il peso maggiore. Le partite della
stagione corrente, incluse le amichevoli estive, prevalgono sullo storico;
le osservazioni raccolte nella squadra precedente hanno un peso ridotto.

Lo storico delle appartenenze osservate è consultabile con:

```bash
python fantagent.py roster-history Napoli
python fantagent.py roster-history Napoli --active-only
```

La riconciliazione è sempre mostrata prima in anteprima:

```bash
python fantagent.py reconcile-players Napoli
python fantagent.py reconcile-players Napoli --apply
```

Le origini riconciliate vengono marcate `MERGED`, non cancellate.

## Ruoli tattici multi-fonte

FotMob integra Diretta con posizione principale e alternative:

```bash
python fantagent.py tactical-roles Napoli --collect
python fantagent.py depth-chart Napoli --season 2026-2027
python fantagent.py lineup Napoli --season 2026-2027 --formation 4-3-3
```

La fonte tattica non modifica autonomamente la rosa: vengono aggiornati
soltanto i giocatori già attivi nell'identità canonica Diretta. Se il
profilo FotMob manca, formazione e gerarchie usano il reparto generale
come fallback.

## Carico calendario

Il carico prima della prossima partita, con giorni di recupero, gare recenti
e rischio di rotazione, si consulta con:

```bash
python fantagent.py schedule-load Napoli --season 2026-2027
```

Questi dati sono inclusi anche nell'analisi integrata.

Quando lo snapshot è associato a una partita, la disponibilità viene
valutata alla data prevista dell'incontro.

Gli infortuni non riducono la titolarità storica. Un giocatore
attualmente indisponibile conserva la probabilità base, mentre la
probabilità finale viene portata a zero.

Per salvare uno snapshot:

```bash
python fantagent.py predict-starters Napoli \
  --season 2026-2027 \
  --save
```

Quando è noto l'identificativo della prossima partita:

```bash
python fantagent.py predict-starters Napoli \
  --season 2026-2027 \
  --save \
  --next-match

python fantagent.py evaluate-predictions RUN_ID
```

## Output JSON

L'analisi integrata può essere consumata da API e dashboard:

```bash
python fantagent.py analyze Napoli \
  --season 2026-2027 \
  --json
```

## Dashboard web

Avviare l'MVP locale:

```bash
python fantagent.py web
```

Aprire quindi `http://127.0.0.1:8000`. La dashboard espone panoramica,
checkpoint delle sorgenti, processi con log live, squadre, rose, freschezza
dei dati, probabile formazione, riepiloghi stagionali, dettaglio partite,
profili giocatore e statistiche SofaScore. La sezione Strumenti consente
inoltre di eseguire tutti i comandi autorizzati di `CLI_REFERENCE.md` come
job senza shell. La documentazione interattiva delle API è
disponibile in `http://127.0.0.1:8000/docs`.

I processi avviati dalla dashboard possono essere interrotti con il pulsante
`Ferma`. I dati già confermati nel database restano disponibili e il
checkpoint consente una successiva ripresa.

La pagina **Importazioni** avvia un aggiornamento selezionabile di API-Football,
SofaScore, Diretta e probabili formazioni. Fantacalcio.it è facoltativo.
Ogni fase ha un proprio esito; un errore conserva i risultati già salvati.

Per avviare lo stesso aggiornamento da terminale:

```bash
.venv/bin/python fantagent.py refresh-all --season 2026-2027
```

I valori predefiniti sono 7 giorni, 3 partite recenti per squadra e un budget di
120 richieste API-Football. Opzioni: `--days`, `--event-limit`,
`--max-requests`, `--sources api_football,sofascore,probable_lineups`.
Diretta usa il proprio aggiornamento incrementale con pause tra profili:
non applica il periodo recente. Il recupero completo è nelle operazioni avanzate.

In **Quando aggiornare** si salvano fonti, limiti, giorni e più orari nel fuso
Europe/Rome. Il servizio deve restare acceso; il browser può essere chiuso.
Non viene recuperata una coda di orari persi. Le sovrapposizioni vengono saltate
e registrate. L'import Fantacalcio.it del martedì viene trasferito in un programma
modificabile, inizializzato da FANTACALCIO_AUTO_IMPORT e FANTACALCIO_IMPORT_SEASON.

Applicare prima la migrazione con `.venv/bin/python -m app.database.migrate`.
Le API sotto `/api/admin/imports` sono riservate agli amministratori.

Per renderla raggiungibile dalla rete locale:

```bash
python fantagent.py web --host 0.0.0.0 --port 8000
```

## Stato e roadmap

Lo stato completo, i limiti noti e i prossimi sviluppi sono documentati
in [STATO_PROGETTO.md](STATO_PROGETTO.md).

Lo stato dell'intero campionato combina checkpoint e database, includendo
anche raccolte precedenti:

```bash
python fantagent.py league-status "Serie A" --season 2026-2027
```

## Test offline

La suite che non effettua richieste di rete si esegue con:

```bash
python offline_test_suite.py
```


## Consultare i voti durante gli import

Da **Importazioni → Apri Voti Tattica90** si apre direttamente **Voti della giornata**.
Scegli una giornata già salvata della stagione corrente dal selettore; non serve
cambiare stagione per consultare i turni precedenti. **Aggiorna elenco** rilegge i dati
conservando i filtri. I voti restano consultabili durante un nuovo import con
indicazione dello stato di aggiornamento e della data del calcolo.
Anche le schede calciatore mantengono voti, medie e dettagli delle presenze salvate;
i nuovi dati vengono mostrati dopo il ricalcolo. CSV/Excel indicano lo stato dei voti.

## Screenshot nel Simulatore Lega VT90

Il simulatore accetta Excel/CSV e screenshot verticali PNG/JPEG di una singola partita
Leghe Classico a due colonne, con ruoli colorati. Le immagini sono lette sul server con
Tesseract, senza API Vision esterne; il file originale resta in memoria durante
l'elaborazione e non viene conservato. Dimensione massima 4 MB e 12 megapixel.

In Ubuntu installare il motore e le lingue prima di usare gli screenshot:

    sudo apt-get install tesseract-ocr tesseract-ocr-ita tesseract-ocr-eng
    tesseract --list-langs

Il Python continua a usare le dipendenze in requirements.txt; non serve pytesseract.
TESSERACT_BIN e TESSDATA_PREFIX sono facoltativi per installazioni personalizzate.
Se il motore o le lingue non sono disponibili, gli screenshot restituiscono 503
mentre Excel e CSV continuano a funzionare.

Prima del caricamento scegliere le regole Classico:
**Cambio modulo** No (Traditional), Sì/Hybrid (prima pari ruolo) o Sì/Dynamic
(ordine panchina), moduli standard consentiti e massimo 1–11 sostituzioni.
La **Riserva d'ufficio** è inizialmente disattivata; attivandola si scelgono modalità
Standard, Unlimited, Unica o Unica Extra e voto politico per portiere/movimento.
I voti proposti 3/4 sono modificabili. Le riserve sono etichettate R.U. e non hanno
un VT90 statistico inventato. Senza copertura, si calcola normalmente in 10, 9
o meno: non serve alcuna conferma. Un VT90 mancante per chi ha un voto nel file
resta un problema di dati, non una ragione per cambiare giocatore.

Premere **Carica e confronta**: il simulatore sceglie l'ultima giornata trascorsa
nel calendario Serie A, abbina i nomi e mostra direttamente le due formazioni con
i voti VT90. Per una partita precedente aprire **Cambia giornata o regole della lega**.
La giornata indicata nel file di lega può essere diversa dalla giornata Serie A.

Vengono mostrate da correggere solo le righe dubbie che possono influire sul risultato.
Le associazioni confermate sono ricordate per questa funzionalità e per l'account;
quelle degli ospiti restano legate al browser per 90 giorni. Gli alias vengono anche
dai profili ufficiali: per esempio Goncalves P. viene riconosciuto come Pote.
I collegamenti provider verificati nel simulatore risolvono anche le identità
separate di Østigård, Ederson D.S., Bowie e Højlund. Un singolo VT90 assente
compare nei dubbi con il motivo e le opzioni di associazione disponibili.
La sezione **Correggi altri dati letti dal file** è facoltativa.

Quando lo screenshot mostra solo FV, si usano i bonus standard locali VT90 per
ricavare il voto base, se i dati sono completi. Questa assunzione compare nel
riepilogo e sulla card; i bonus si possono modificare secondo le regole della lega.
Nessuno zero viene inventato in assenza di dati. Letture numeriche discordanti e
presenze incerte restano da correggere. I CSV/Excel con V e FV conservano FV−V.

Se manca l'intera giornata viene mostrato un avviso unico: aggiornare calendario,
statistiche e VT90 dalle Importazioni oppure selezionare una giornata precedente.
Non vengono usati voti di altre stagioni o giornate per colmare i dati mancanti.
Le PNG Feed e Storia includono entrambe le formazioni effettive affiancate con
ruoli, voti VT90, fantavoti comprensivi di bonus/malus e totali.
Le API di revisione completa restano disponibili per compatibilità; il flusso
automatico non richiede la spunta generale. Card e link usano lo snapshot esatto
del confronto; i link già pubblicati conservano il risultato originale.

Letture OCR limitate a due contemporaneamente e a circa 26 secondi per immagine;
valgono le quote di caricamento del simulatore, inclusi i tentativi OCR elaborati
senza successo. Le associazioni ricordate richiedono la migrazione 059.

Verifica mirata, inclusi test OCR nativi quando Tesseract è disponibile:

    .venv/bin/python -m unittest test_league_screenshot test_league_automatic test_league_simulator test_public_access test_import_automation test_probable_source_choices -v

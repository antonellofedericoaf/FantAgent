> Stato aggiornato al 27 novembre 2026: importazioni, schedulazioni e probabili formazioni completate. Leggere il checkpoint corrente in [RIPRESA_LAVORI.md](RIPRESA_LAVORI.md) prima delle sezioni storiche seguenti.

# FantAgent - Stato progetto 17/08/2026

Versione applicativa corrente: `0.3.0`.

## Obiettivo

FantAgent riceve il nome di una squadra e costruisce un database storico
multi-fonte per fantacalcio, Sorare, scouting e previsione delle formazioni.

La pipeline resta separata per responsabilità:

```text
CLI -> Service -> Collector -> Parser -> DTO -> Repository -> Database
```

Diretta.it è la prima fonte implementata, non la fonte unica futura.

## Stack

- Python
- PostgreSQL
- SQLAlchemy
- Playwright
- BeautifulSoup
- Typer
- Rich
- WSL2

## Raccolta Diretta funzionante

- risoluzione della squadra dal nome;
- rosa completa e sincronizzazione giocatori attivi/inattivi;
- profili giocatore;
- partite paginate;
- partite ufficiali e amichevoli;
- normalizzazione della stagione calcistica;
- amichevoli estive attribuite alla stagione successiva;
- separazione partite di club e nazionali;
- minuti, titolare/subentrato, gol, assist e voto;
- cartellini;
- parate e tiri affrontati per i portieri;
- panchina, non convocato e infortunato;
- storico infortuni completo;
- salvataggio idempotente senza duplicare le osservazioni.
- checkpoint su database dopo ogni giocatore;
- tentativi automatici e pausa configurabile tra profili;
- report finale con profili completati e da riprovare.

## Database

Tabelle principali:

- `teams`
- `players`
- `player_external_identities`
- `matches`
- `appearances`
- `player_stats`
- `player_injuries`
- `events`
- `sources`
- `lineups`
- `player_scores`
- `starter_predictions`
- `prediction_runs`
- `schema_migrations`

Migrazioni applicate:

- `001_player_match_stats.sql`
- `002_appearance_substitutions.sql`
- `003_appearance_played.sql`
- `004_match_competition_scope.sql`
- `005_player_injuries.sql`
- `006_player_injury_sync.sql`
- `007_starter_predictions.sql`
- `008_prediction_runs.sql`
- `009_player_external_identity.sql`
- `010_player_external_identities.sql`
- `011_match_schedule.sql`
- `012_player_team_memberships.sql`
- `013_prediction_transfer_context.sql`
- `014_player_merges.sql`
- `015_player_tactical_profiles.sql`

## Stato Napoli

- 34 giocatori nella rosa Diretta attiva;
- 34/34 profili con partite di club 2025/26 raccolte;
- 1.580 osservazioni 2025/26 lette nell'ultimo lotto completo;
- 1.474 osservazioni inserite e 106 aggiornate;
- zero profili falliti dopo la raccolta completa;
- 34/34 profili con storico infortuni sincronizzato;
- 340 episodi storici d'infortunio salvati;
- 13 prossime partite 2026/27 salvate dal calendario;
- nessun giocatore senza campione nella raccolta 2026/27;
- Gilmour attualmente infortunato al ginocchio, rientro indicato
  il 01/08/2026;
- Meret attualmente attivo.
- prossimo incontro: Napoli-Osasuna, 05/08/2026 alle 18:30.

Gli 8 record legacy duplicati sono stati riconciliati con le identità
Diretta canoniche. I record origine sono conservati con stato `MERGED`.
Caprile e Kvaratskhelia sono stati marcati `INACTIVE` perché non presenti
nella rosa corrente. L'audit non segnala più record legacy attivi o
possibili duplicati.

## Ruoli tattici FotMob

FotMob è la seconda fonte attiva ed è responsabile esclusivamente dei
ruoli tattici:

- 30/34 giocatori della rosa Diretta associati;
- posizione principale e posizioni alternative;
- identità FotMob salvata separatamente;
- nessuna modifica della rosa basata sulla sola fonte FotMob;
- fallback al reparto generale per i quattro profili non associati;
- gerarchie dirette per ruolo tattico;
- slot tattici nei moduli supportati.
- mapping FotMob esplicito per i nomi ambigui, incluso Fiorentina (`8535`);
- retry anche sulla navigazione iniziale della squadra, oltre ai profili dei
  singoli calciatori.
- raccolta rosa/fixture HTTP-first con fallback Playwright limitato da timeout;
  verificata sul Como con 30 giocatori e 13 fixture senza renderer.
- storico infortuni limitato alle stagioni raccolte, mantenendo gli eventi
  aperti che attraversano il confine iniziale.
- comando `prune-injuries` con anteprima e applicazione esplicita per
  riallineare anche i dati importati in precedenza.

## Disponibilità

Stati normalizzati:

- `active`
- `injured`
- `suspended`
- `not_called`
- `unused_bench`
- `unknown`

Lo storico infortuni sincronizzato è prioritario rispetto alla deduzione
dall'ultima partita. Ogni stato espone fonte e data dell'ultimo controllo.

Le assenze per infortunio non abbassano la percentuale storica di
titolarità. L'indisponibilità azzera invece la probabilità attuale,
conservando separata la probabilità sportiva di base.

## Modello titolarità v1.3

Modello euristico e trasparente:

- 50% titolarità nelle ultime 5 osservazioni;
- 20% titolarità nelle ultime 10;
- 15% presenza nelle ultime 10;
- 15% minuti nelle ultime 10;
- infortuni esclusi dal campione storico;
- infortunio o squalifica corrente: probabilità finale 0%;
- per una partita bersaglio usa la disponibilità prevista alla sua data;
- confidenza calcolata sulla dimensione del campione.
- completamento del campione con la squadra precedente per i nuovi
  acquisti;
- penalizzazione temporanea di probabilità e confidenza finché non
  aumentano le partite con il nuovo club;
- esclusione automatica dei giocatori non più nella rosa attiva.
- peso decrescente per recenza, con priorità alle ultime quattro partite;
- priorità alla stagione corrente, comprese le amichevoli estive;
- peso fortemente ridotto per le osservazioni nella squadra precedente.

Non è ancora un modello ML e non considera ancora avversario, allenatore,
ruolo tattico preciso, calendario ravvicinato o formazione annunciata.

## Gerarchie e probabile formazione

Gerarchie disponibili per reparto:

- portieri;
- difensori;
- centrocampisti;
- attaccanti.

Moduli supportati:

- `4-3-3`
- `3-4-3`
- `3-5-2`
- `4-2-3-1`

I ruoli sono ancora ampi. Terzino, centrale, mediano, trequartista e ala
richiederanno una fonte con posizioni tattiche più dettagliate.

## Comandi principali

```bash
# Rosa, partite e statistiche
python fantagent.py collect Napoli --season 2026-2027

# Raccolta storica robusta dell'intera rosa
python fantagent.py collect Napoli --season 2025-2026 \
  --official-only --scope club --retries 2 --delay 1

# Storico infortuni di tutta la rosa
python fantagent.py collect Napoli --injuries

# Club e nazionale separati
python fantagent.py matches Napoli --scope club
python fantagent.py matches Napoli --scope national

# Riepilogo e ranking
python fantagent.py summary Napoli --season 2026-2027
python fantagent.py ranking Napoli --season 2026-2027

# Infortunati
python fantagent.py injuries Napoli --active-only

# Probabilità individuale
python fantagent.py predict-starters Napoli --season 2026-2027

# Gerarchie e formazione
python fantagent.py depth-chart Napoli --season 2026-2027
python fantagent.py lineup Napoli --season 2026-2027 --formation 4-3-3

# Analisi integrata
python fantagent.py analyze Napoli --season 2026-2027 --formation 4-3-3 --save-prediction

# Analisi strutturata per API e dashboard
python fantagent.py analyze Napoli --season 2026-2027 --json

# Salvataggio e consultazione snapshot previsionali
python fantagent.py predict-starters Napoli --season 2026-2027 --save --next-match
python fantagent.py prediction-history Napoli --player Politano
python fantagent.py evaluate-predictions RUN_ID
python fantagent.py evaluate-ready --season 2026-2027
python fantagent.py evaluate-ready --season 2026-2027 --apply

# Prossime partite
python fantagent.py fixtures Napoli --season 2026-2027

# Entrate e uscite osservate nella rosa
python fantagent.py roster-history Napoli

# Anteprima e applicazione riconciliazione
python fantagent.py reconcile-players Napoli
python fantagent.py reconcile-players Napoli --apply

# Ruoli tattici da FotMob
python fantagent.py tactical-roles Napoli --collect

# Carico calendario e rischio rotazione
python fantagent.py schedule-load Napoli --season 2026-2027

# Squalifiche e altre indisponibilità
python fantagent.py availability Napoli --active-only

# Importazione completa della Serie A
python fantagent.py collect-league "Serie A" \
  --season 2026-2027 --previous-season --full

# Stato e copertura dell'importazione
python fantagent.py league-status "Serie A" --season 2026-2027

# Aggiornamento settimanale incrementale
python fantagent.py collect-league "Serie A" \
  --season 2026-2027 --full --incremental

# Qualità e copertura dati
python fantagent.py audit Napoli --season 2026-2027
```

Tutti i comandi, le opzioni e le combinazioni consigliate sono documentati
in [CLI_REFERENCE.md](CLI_REFERENCE.md).

## Limiti noti

- il campione estivo 2026/27 contiene attualmente due amichevoli:
  le probabilità hanno quindi confidenza bassa;
- la stagione 2025/26 include anche le precedenti squadre dei giocatori
  arrivati successivamente al Napoli: il modello v2 dovrà pesare
  continuità, trasferimenti e adattamento alla nuova squadra;
- il ruolo Diretta è generico e non basta per collocare precisamente
  i giocatori sul campo;
- le squalifiche hanno un collector ufficiale Lega Serie A; convocazioni e
  indisponibilità non disciplinari non hanno ancora collector automatici;
- il rischio rotazione da calendario è al momento un indicatore informativo
  e non modifica direttamente la probabilità di titolarità;
- gli snapshot possono essere associati automaticamente alla prossima partita
  salvata e valutati con copertura, accuratezza e Brier score;
- `prediction-metrics` aggrega le valutazioni per squadra, stagione, versione
  del modello o ultime N osservazioni.
- `compare-models` confronta versioni diverse soltanto sulle partite comuni,
  con accuratezza pesata e Brier score.
- `snapshot-ready` genera in modalità batch gli snapshot mancanti per le
  partite imminenti ed evita duplicati squadra/partita/modello.
- `prediction-cycle` orchestra snapshot, valutazioni automatiche e dashboard
  delle metriche, con anteprima predefinita e modalità `--apply`.
- le esecuzioni reali del ciclo hanno lock esclusivo, recupero dei lock
  obsoleti e storico JSONL con durata, risultato ed errori.
- `data-freshness` misura età della rosa e copertura/età degli infortuni;
  `prediction-cycle --apply` blocca automaticamente le squadre obsolete,
  salvo deroga esplicita `--allow-stale`.
- `league-status` separa i totali del run dalla copertura della stagione
  corrente e precedente; gli ID FotMob delle squadre Serie A ambigue sono
  risolti esplicitamente.
- primo collector SofaScore operativo per identità partita, lineup, modulo,
  presenze e statistiche avanzate disponibili; Como-Paris FC validata.
- `lineup` usa di default il modulo recente ponderato (`--formation auto`)
  e mantiene il 4-3-3 soltanto come fallback senza storico.
- servizio e timer `systemd --user` installabili per l'esecuzione giornaliera
  del ciclo previsionale, con procedura di disinstallazione.

## Validazione Celtic-Milan

- Celtic-Milan 2-2 validata come caso SofaScore completo.
- Riconciliati 20 calciatori del Milan e salvate le statistiche individuali.
- Aggiunto l'alias sorgente `AC Milan -> Milan`.
- Confermati i moduli Celtic 4-3-3 e Milan 3-4-2-1.
- Verificata l'idempotenza tramite external ID SofaScore.

## Import SofaScore incrementale di campionato

- Aggiunto `collect-sofascore-league` per le 20 squadre configurate.
- La modalità predefinita importa soltanto gli external ID non ancora
  presenti; `--full` forza il ricontrollo.
- Supportati `--since`, `--resume`, `--dry-run`, `--team-limit` ed
  `--event-limit`.
- Checkpoint atomico separato in `data/sofascore_checkpoints/`.
- Deduplicazione delle partite condivise tra due squadre nello stesso run.
- Anteprima reale Atalanta 2026-2027: 30 eventi scoperti, 2 nuovi selezionati.
- Aggiunti `sofascore-matches` per trovare match ID e copertura dati e
  ordinamenti configurabili in `sofascore-stats`.

## Prossimi passi

1. Automatizzare le convocazioni e le indisponibilità non disciplinari.
2. Integrare nel modello il rischio rotazione solo se il backtest lo supporta.
3. Automatizzare il refresh mirato delle sole squadre risultate obsolete.

## Dashboard web MVP

- Aggiunta API FastAPI sopra i Service esistenti.
- Dashboard responsive con panoramica, metriche e checkpoint.
- Elenco squadre con rosa, partite e indisponibilità.
- Pagina analisi con freschezza e probabile formazione.
- Import Diretta e SofaScore avviabili come job in background.
- Stato e log dei job aggiornati tramite polling.
- API SofaScore per indice partite e statistiche avanzate.
- Avvio locale con `python fantagent.py web`.
- Sezione statistiche con gli stessi filtri di `summary` e `matches`.
- Profili giocatore con aggregato stagionale, dettaglio partite, infortuni
  e dati SofaScore.
- Console web allowlist per i 36 comandi operativi di `CLI_REFERENCE.md`.
- Cancellazione dei job dalla UI con terminazione del gruppo Playwright.
- Deduplicazione multi-fonte delle presenze: Diretta alimenta minuti e
  presenze, SofaScore arricchisce la gara senza raddoppiare i conteggi.
- Normalizzazione centralizzata dei nomi squadra con protezione U23 e
  deduplicazione di sicurezza per data/risultato/fonte.
- La media minuti esclude le presenze prive di minutaggio e pubblica la
  copertura del campione utilizzato.

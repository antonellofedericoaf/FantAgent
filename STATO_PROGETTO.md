# FantAgent - Stato progetto 29/07/2026

Versione applicativa corrente: `0.2.0`.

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

## Stato Napoli

- 34 giocatori nella rosa Diretta attiva;
- 34/34 profili con storico infortuni sincronizzato;
- 340 episodi storici d'infortunio salvati;
- 13 prossime partite 2026/27 salvate dal calendario;
- nessun giocatore senza campione nella raccolta 2026/27;
- Gilmour attualmente infortunato al ginocchio, rientro indicato
  il 01/08/2026;
- Meret attualmente attivo.
- prossimo incontro: Napoli-Osasuna, 05/08/2026 alle 18:30.

Sono presenti 10 record legacy creati prima dell'introduzione degli
identificativi esterni. Le nuove analisi li escludono senza cancellarli.
L'audit individua 8 possibili coppie duplicate.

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

## Modello titolarità v1.1

Modello euristico e trasparente:

- 50% titolarità nelle ultime 5 osservazioni;
- 20% titolarità nelle ultime 10;
- 15% presenza nelle ultime 10;
- 15% minuti nelle ultime 10;
- infortuni esclusi dal campione storico;
- infortunio o squalifica corrente: probabilità finale 0%;
- per una partita bersaglio usa la disponibilità prevista alla sua data;
- confidenza calcolata sulla dimensione del campione.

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

# Prossime partite
python fantagent.py fixtures Napoli --season 2026-2027

# Qualità e copertura dati
python fantagent.py audit Napoli --season 2026-2027
```

## Limiti noti

- il campione estivo 2026/27 contiene attualmente due amichevoli:
  le probabilità hanno quindi confidenza bassa;
- della stagione ufficiale 2025/26 sono stati raccolti in profondità
  soltanto Meret e Politano;
- restano record legacy da riconciliare, senza cancellazioni automatiche;
- il ruolo Diretta è generico e non basta per collocare precisamente
  i giocatori sul campo;
- squalifiche e convocazioni in nazionale non hanno ancora collector
  autonomi;
- gli snapshot possono essere associati automaticamente alla prossima partita
  salvata e valutati con copertura, accuratezza e Brier score;

## Prossimi passi

1. Riconciliazione assistita dei record legacy con le identità canoniche.
2. Ruoli tattici dettagliati tramite una seconda fonte.
3. Aggiornare automaticamente i run dopo la partita bersaglio.
4. Calendario prossimo incontro e giorni di recupero.
5. Squalifiche e indisponibilità non mediche.
6. Concorrenza diretta per posizione tattica.
7. Modello v2 con forma pesata, rotazioni e congestione calendario.
8. Validazione delle previsioni contro formazioni realmente schierate.

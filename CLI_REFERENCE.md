# FantAgent - Manuale CLI

Questo documento raccoglie tutti i comandi disponibili in `fantagent.py`, le
opzioni combinabili e i principali flussi di utilizzo.

La guida generata direttamente dal programma è sempre disponibile con:

```bash
python fantagent.py --help
python fantagent.py COMANDO --help
```

## Convenzioni comuni

- `TEAM` è il nome della squadra, per esempio `Napoli`.
- Le stagioni usano il formato `AAAA-AAAA`, per esempio `2026-2027`.
- Le date usano il formato ISO `AAAA-MM-GG`.
- `--scope club` considera solo le partite di club ed è il valore predefinito.
- `--scope national` considera solo le partite delle nazionali.
- `--scope all` considera entrambe le raccolte.
- `--friendlies-only` e `--official-only` sono sempre alternativi.
- Le opzioni dello stesso comando possono essere combinate salvo i vincoli
  espressamente indicati.

## Comandi di base

```bash
# Versione
python fantagent.py version

# Informazioni sulla squadra
python fantagent.py team Napoli
```

## Raccolta dati: `collect`

Raccoglie la rosa da Diretta.it e, su richiesta, presenze, partite e infortuni.

```bash
python fantagent.py collect TEAM [OPZIONI]
```

Opzioni:

- `--season TEXT`: limita la raccolta a una stagione.
- `--friendlies-only`: soltanto amichevoli.
- `--official-only`: soltanto competizioni ufficiali.
- `--scope club|national|all`: predefinito `club`.
- `--from-date AAAA-MM-GG` e `--to-date AAAA-MM-GG`.
- `--player-matches`: raccoglie lo storico delle partite dei giocatori.
- `--player-limit INTEGER`: limita i giocatori, minimo `1`.
- `--player TEXT`: raccoglie un solo giocatore della rosa.
- `--injuries`: aggiorna anche gli infortuni.
- `--incremental`: modalità rapida. Per ogni giocatore riparte da tre giorni
  prima dell'ultima partita salvata; i nuovi giocatori vengono raccolti
  integralmente. Gli infortuni controllati nelle ultime 12 ore e i ruoli
  tattici aggiornati nelle ultime 72 ore vengono saltati.
- `--retries INTEGER`: da `0` a `5`, predefinito `2`.
- `--delay FLOAT`: pausa tra i profili, da `0` a `30`, predefinita `1`.

Esempi:

```bash
python fantagent.py collect Napoli
python fantagent.py collect Napoli --player-matches --injuries
python fantagent.py collect Napoli --player-matches --player Politano
python fantagent.py collect Napoli --player-matches --player Meret
python fantagent.py collect Napoli --player-matches --season 2026-2027 --friendlies-only
python fantagent.py collect Napoli --player-matches --scope national
python fantagent.py collect Napoli --player-matches --scope club --official-only --from-date 2026-08-01 --to-date 2027-05-31
python fantagent.py collect Napoli --player-matches --player-limit 2 --delay 0
python fantagent.py collect Napoli --season 2026-2027 --player-matches --injuries --incremental
```

## Raccolta campionato: `collect-league`

Scopre automaticamente le squadre del campionato e replica per ciascuna la
pipeline completa usata per il Napoli.

```bash
python fantagent.py collect-league LEAGUE [OPZIONI]
```

Opzioni:

- `--season AAAA-AAAA`: stagione corrente.
- `--full`: include partite, infortuni, calendario, ruoli tattici FotMob,
  riconciliazione in anteprima e audit.
- `--previous-season`: aggiunge la stagione ufficiale precedente; richiede
  `--season`.
- `--incremental`: aggiorna sempre la rosa e usa finestre delta per partite,
  infortuni e ruoli tattici. Prima confronta il feed leggero dei risultati:
  se non esistono nuove partite completate non apre i profili, non controlla
  gli infortuni e non richiama FotMob. I nuovi acquisti vengono comunque
  elaborati almeno una volta. Non è compatibile con `--previous-season`.
- `--resume`: salta le squadre completate e riprova quelle fallite o parziali.
- `--discover-only`: mostra squadre e URL senza raccogliere dati.
- `--team-limit INTEGER`: limita il numero di squadre.
- `--player-limit INTEGER`: limita i giocatori per squadra.
- `--retries INTEGER`: nuovi tentativi per profilo e per raccolta iniziale
  della squadra, da `0` a `5`. Con il valore predefinito `2` vengono eseguiti
  al massimo tre tentativi.
- `--delay FLOAT`: pausa tra giocatori, predefinita `1`.
- `--team-delay FLOAT`: pausa tra squadre, predefinita `2`.

Esempi:

```bash
python fantagent.py collect-league "Serie A" --discover-only

# Test ridotto
python fantagent.py collect-league "Serie A" --season 2026-2027 --full --team-limit 2 --player-limit 2 --delay 0 --team-delay 0

# Stagione corrente e precedente, intera Serie A
python fantagent.py collect-league "Serie A" --season 2026-2027 --previous-season --full

# Ripresa dopo un'interruzione
python fantagent.py collect-league "Serie A" --season 2026-2027 --previous-season --full --resume

# Aggiornamento periodico, dopo la prima importazione completa
python fantagent.py collect-league "Serie A" --season 2026-2027 --full --incremental

# Importazione completa forzata, senza TTL o finestre delta
python fantagent.py collect-league "Serie A" --season 2026-2027 --full

# Ripresa di un aggiornamento incrementale interrotto
python fantagent.py collect-league "Serie A" --season 2026-2027 --full --incremental --resume
```

I checkpoint sono salvati in `data/league_checkpoints/`, esclusa da Git. Una
squadra è completata soltanto se i profili e la raccolta tattica terminano
senza errori. `--resume` deve essere rilanciato con la stessa combinazione di
`--full`, `--previous-season` e `--incremental` usata all'avvio.

La rosa e i fixture Diretta vengono richiesti prima tramite HTTP, evitando il
renderer Chromium quando la risposta contiene già i dati completi. Playwright
rimane come fallback; anche l'estrazione dell'HTML dal browser ha un timeout di
30 secondi, così una pagina anomala non può bloccare indefinitamente il run.

Lo storico infortuni viene limitato alle stagioni richieste. Con la sola
`--season 2026-2027` usa il periodo 1 luglio 2026–30 giugno 2027; aggiungendo
`--previous-season` parte dal 1 luglio 2025. Gli infortuni ancora aperti che
attraversano l'inizio del periodo vengono comunque conservati.

### Pulizia storico infortuni: `prune-injuries`

Mostra o rimuove dal database gli eventi completamente esterni alle stagioni
mantenute. La modalità predefinita è una semplice anteprima.

```bash
python fantagent.py prune-injuries --season 2026-2027 --include-previous
python fantagent.py prune-injuries --season 2026-2027 --include-previous --apply
python fantagent.py prune-injuries --season 2026-2027 --team Napoli
```

Gli eventi ancora aperti o sovrapposti all'inizio del periodo non vengono
rimossi.

## Stato importazione: `league-status`

I conteggi `Profili run` e `Righe run` descrivono l'intera importazione.
Profili, presenze e copertura della stagione richiesta sono mostrati
separatamente da quelli della stagione precedente, quando disponibile. Una
squadra senza gare concluse nella nuova stagione mantiene quindi visibile lo
storico già importato.

## Integrazione SofaScore

Importa una singola partita quando Diretta non contiene la formazione:

```bash
python fantagent.py collect-sofascore \
  "https://www.sofascore.com/football/match/paris-fc-como/eebsvwc"
```

Esempio verificato con statistiche individuali complete:

```bash
python fantagent.py collect-sofascore \
  "https://www.sofascore.com/football/match/ac-milan-celtic/cXsRdb"
```

Per Celtic-Milan 2-2 vengono acquisiti, tra gli altri, minuti, gol,
assist, voto, passaggi tentati/completati, passaggi chiave, tiri,
contrasti, intercetti, duelli e parate. I campi aggiuntivi non ancora
normalizzati restano disponibili nel dato grezzo SofaScore.

Per aggiornare tutte le squadre configurate importando soltanto gli eventi
SofaScore non ancora presenti:

```bash
python fantagent.py collect-sofascore-league "Serie A" \
  --season 2026-2027
```

Anteprima del delta senza scrivere partite:

```bash
python fantagent.py collect-sofascore-league "Serie A" \
  --season 2026-2027 --dry-run
```

È possibile restringere la ricerca a una data:

```bash
python fantagent.py collect-sofascore-league "Serie A" \
  --season 2026-2027 --since 2026-07-20
```

Opzioni: `--full` ricontrolla gli eventi già salvati, `--resume` riprende
il checkpoint, `--team-limit N` limita le squadre, `--event-limit N` limita
gli eventi per squadra e `--json` produce il report JSON.

Il checkpoint è in `data/sofascore_checkpoints/`. Nel delta gli external ID
già presenti vengono ignorati; una partita condivisa da due squadre viene
elaborata una sola volta nello stesso run.

Per consultare le statistiche individuali importate:

```bash
python fantagent.py sofascore-stats Milan --season 2026-2027
```

Per trovare il `match_id` di una partita:

```bash
python fantagent.py sofascore-matches Milan --season 2026-2027
```

La vista mostra match ID interno, ID evento SofaScore, data, partita,
risultato, competizione, numero di lineup, giocatori riconciliati e
giocatori con statistiche. Filtri disponibili:

```bash
python fantagent.py sofascore-matches Milan --with-stats-only
python fantagent.py sofascore-matches Milan --friendlies-only
python fantagent.py sofascore-matches Milan \
  --from-date 2026-07-01 --to-date 2026-08-31
python fantagent.py sofascore-matches Milan \
  --sort-by players_with_stats --order desc
```

Filtri disponibili:

```bash
python fantagent.py sofascore-stats Milan --match-id 4008
python fantagent.py sofascore-stats Milan --player Camarda
python fantagent.py sofascore-stats Milan --season 2026-2027 --json
python fantagent.py sofascore-stats Milan \
  --sort-by rating --order desc
```

La tabella mostra titolarità, minuti, gol, assist, voto, passaggi
completati/tentati e sbagliati, passaggi chiave, tiri, tiri in porta,
contrasti, intercetti, duelli vinti e parate.
`--sort-by` accetta `date`, `player`, `minutes`, `goals`, `assists`,
`rating`, i campi dei passaggi, `key_passes`, `shots`,
`shots_on_target`, `tackles`, `interceptions`, `duels_won` e `saves`.

Per acquisire gli ultimi eventi conclusi di una squadra:

```bash
python fantagent.py collect-sofascore-team \
  "https://www.sofascore.com/football/team/como/2704" \
  --team-id 2704 --season 2026-2027 --limit 10
```

Lineup e statistiche avanzate hanno coperture indipendenti: una partita può
avere le formazioni ma non i passaggi o le altre statistiche individuali.
Ogni record conserva `source=sofascore` e non sovrascrive la fonte Diretta.

Legge in sicurezza il checkpoint dell'importazione, anche mentre
`collect-league` è in esecuzione. Per impostazione predefinita combina il
checkpoint con i dati già presenti nel database, includendo quindi anche
squadre importate prima dell'introduzione di `collect-league`.

```bash
python fantagent.py league-status "Serie A" --season 2026-2027
```

La tabella mostra per ogni squadra stato, rosa attiva, profili completati,
partite, infortuni, ruoli tattici, copertura ed errori.

Gli stati aggiuntivi della vista combinata sono:

- `imported_before_checkpoint`: squadra presente nel database ma raccolta
  prima del run corrente;
- `not_imported`: squadra del campionato non ancora presente nel database.

Opzioni:

- `--team TEXT`: filtra una squadra.
- `--errors-only`: mostra soltanto squadre con errori.
- `--incomplete-only`: mostra squadre parziali, fallite o in corso.
- `--checkpoint-only`: limita la vista al singolo run `collect-league`.
- `--json`: produce un output strutturato.

```bash
python fantagent.py league-status "Serie A" --season 2026-2027 --team Atalanta
python fantagent.py league-status "Serie A" --season 2026-2027 --errors-only
python fantagent.py league-status "Serie A" --season 2026-2027 --incomplete-only
python fantagent.py league-status "Serie A" --season 2026-2027 --json
```

## Partite: `matches`

```bash
python fantagent.py matches TEAM [OPZIONI]
```

Opzioni: `--player TEXT`, `--season TEXT`, `--friendlies-only`,
`--official-only`, `--scope club|national|all`, `--from-date AAAA-MM-GG`,
`--to-date AAAA-MM-GG`.

```bash
python fantagent.py matches Napoli
python fantagent.py matches Napoli --player Meret --season 2025-2026
python fantagent.py matches Napoli --season 2026-2027 --friendlies-only
python fantagent.py matches Napoli --player Politano --scope national
```

## Riepilogo: `summary`

Riepiloga presenze, titolarità, minuti e statistiche.

```bash
python fantagent.py summary TEAM [OPZIONI]
```

Accetta tutti i filtri di `matches`, più:

- `--sort minutes|appearances|starts|goals|rating|saves`, predefinito `minutes`.
- `--limit INTEGER`, minimo `1`.

```bash
python fantagent.py summary Napoli --season 2025-2026
python fantagent.py summary Napoli --season 2026-2027 --friendlies-only --sort starts
python fantagent.py summary Napoli --player Meret --sort saves
python fantagent.py summary Napoli --scope national --sort appearances
```

La media minuti usa soltanto le presenze per cui il minutaggio è realmente
disponibile. Le presenze senza minutaggio restano nel totale `PG`, ma non
vengono interpretate come zero minuti. API e dashboard mostrano anche numero
di partite con minuti noti e percentuale di copertura.

## Ranking: `ranking`

```bash
python fantagent.py ranking TEAM [OPZIONI]
```

Opzioni:

- `--season TEXT`, `--player TEXT`, `--position POR|DIF|CEN|ATT`.
- `--friendlies-only`, `--official-only`, `--scope club|national|all`.
- `--injury-status all|active|injured|suspended|not_called|unused_bench`.
- `--status`: alias di `--injury-status`.
- `--from-date AAAA-MM-GG`, `--to-date AAAA-MM-GG`.
- `--min-appearances INTEGER`, predefinito `1`.
- `--limit INTEGER`, predefinito `10`.

```bash
python fantagent.py ranking Napoli --season 2025-2026
python fantagent.py ranking Napoli --position CEN --limit 5
python fantagent.py ranking Napoli --season 2026-2027 --friendlies-only
python fantagent.py ranking Napoli --status active --min-appearances 3
```

## Disponibilità e rosa

### `injuries`

```bash
python fantagent.py injuries TEAM [--player TEXT] [--active-only]
python fantagent.py injuries Napoli --active-only
python fantagent.py injuries Napoli --player Meret
```

### `roster-history`

Mostra lo storico di appartenenza, inclusi nuovi acquisti e giocatori ceduti.

```bash
python fantagent.py roster-history TEAM [--player TEXT] [--active-only]
python fantagent.py roster-history Napoli --active-only
python fantagent.py roster-history Napoli --player Politano
```

### `reconcile-players`

Individua e unifica profili duplicati o legacy. Senza `--apply` produce soltanto
un'anteprima sicura.

```bash
python fantagent.py reconcile-players Napoli
python fantagent.py reconcile-players Napoli --apply
```

### `tactical-roles`

Mostra i ruoli tattici; `--collect` li aggiorna prima da FotMob.

```bash
python fantagent.py tactical-roles Napoli
python fantagent.py tactical-roles Napoli --collect
```

### `availability`

Gestisce squalifiche e indisponibilità non mediche. Gli stati ammessi sono
`suspended`, `not_called`, `international_duty`, `personal` e `doubtful`.

Opzioni di consultazione: `--player TEXT`, `--active-only`,
`--on-date AAAA-MM-GG`.

Per aggiungere un evento si usano `--add-status`, `--player` e `--from-date`.
Sono disponibili anche `--to-date`, `--reason` e `--source`.

```bash
# Eventi attualmente validi
python fantagent.py availability Napoli --active-only

# Disponibilità alla data della prossima partita
python fantagent.py availability Napoli --active-only --on-date 2026-08-05

# Squalifica valida per una partita
python fantagent.py availability Napoli --player Politano --add-status suspended --from-date 2026-08-22 --to-date 2026-08-22 --reason "Una giornata"

# Giocatore in dubbio: viene segnalato ma non escluso automaticamente
python fantagent.py availability Napoli --player Meret --add-status doubtful --from-date 2026-08-05 --reason "Da valutare"
```

### `suspensions`

Raccoglie dalla fonte ufficiale Lega Serie A i provvedimenti del Giudice
Sportivo. Conserva il numero di turni e, quando il calendario è disponibile,
crea indisponibilità sulle successive gare ufficiali.

```bash
# Ultimo comunicato rilevato automaticamente
python fantagent.py suspensions --collect

# Articolo ufficiale specifico
python fantagent.py suspensions --collect --url URL_ARTICOLO

# Consultazione
python fantagent.py suspensions --season 2026-2027
python fantagent.py suspensions --team Napoli
```

## Previsioni di titolarità: `predict-starters`

Le gare recenti hanno più peso; le presenze con la squadra attuale contano più
di quelle con la squadra precedente. L'indisponibilità viene mostrata senza
abbassare artificialmente la percentuale storica di titolarità.

```bash
python fantagent.py predict-starters TEAM [OPZIONI]
```

Opzioni:

- `--season TEXT`, `--position POR|DIF|CEN|ATT`.
- `--friendlies-only`, `--official-only`, `--scope club|national|all`.
- `--include-no-data`.
- `--save`: salva uno snapshot.
- `--target-match INTEGER`: associa lo snapshot a una partita.
- `--next-match`: lo associa alla prossima partita.
- `--limit INTEGER`, predefinito `20`.

Vincoli:

- `--target-match` e `--next-match` sono alternativi e richiedono `--save`.
- `--save` non è compatibile con `--position`, perché uno snapshot rappresenta
  l'intera rosa.

```bash
python fantagent.py predict-starters Napoli --season 2026-2027
python fantagent.py predict-starters Napoli --position ATT --limit 10
python fantagent.py predict-starters Napoli --season 2026-2027 --friendlies-only
python fantagent.py predict-starters Napoli --season 2026-2027 --save --next-match
python fantagent.py predict-starters Napoli --save --target-match 123
```

## Gerarchie: `depth-chart`

Opzioni: `--season TEXT`, `--scope club|national|all`, `--official-only`,
`--friendlies-only`.

```bash
python fantagent.py depth-chart Napoli --season 2026-2027
python fantagent.py depth-chart Napoli --season 2026-2027 --friendlies-only
```

## Formazione: `lineup`

Opzioni: `--season TEXT`, `--formation 4-3-3|3-4-3|3-5-2|4-2-3-1`,
`--scope club|national|all`, `--official-only`, `--friendlies-only`.
Il modulo predefinito è `4-3-3`.

```bash
python fantagent.py lineup Napoli --season 2026-2027
python fantagent.py lineup Napoli --season 2026-2027 --formation 3-5-2
python fantagent.py lineup Napoli --season 2026-2027 --formation 4-2-3-1
```

## Carico calendario: `schedule-load`

Calcola giorni di recupero, gare negli ultimi 7 e 14 giorni, minuti recenti e
rischio di rotazione. Senza `--target-match` usa la prossima gara programmata.

Opzioni: `--season TEXT`, `--target-match INTEGER`, `--limit INTEGER`
(predefinito `20`).

```bash
python fantagent.py schedule-load Napoli --season 2026-2027
python fantagent.py schedule-load Napoli --target-match 123
python fantagent.py schedule-load Napoli --season 2026-2027 --limit 10
```

## Validazione rotazioni: `validate-rotation`

Esegue un backtest sui giocatori titolari nella gara precedente e confronta
il tasso con cui perdono il posto nei livelli di rischio `low`, `medium` e
`high`.

```bash
python fantagent.py validate-rotation Napoli --season 2025-2026
python fantagent.py validate-rotation Napoli --season 2025-2026 --details
python fantagent.py validate-rotation Napoli --season 2025-2026 --json
```

`--min-samples` stabilisce il campione minimo necessario per formulare una
conclusione; il valore predefinito è `10`.

## Analisi integrata: `analyze`

Include disponibilità, gerarchie, formazione, alert e carico del calendario.

Opzioni: `--season TEXT`, `--formation 4-3-3|3-4-3|3-5-2|4-2-3-1`,
`--scope club|national|all`, `--official-only`, `--friendlies-only`, `--json`,
`--save-prediction`.

```bash
python fantagent.py analyze Napoli --season 2026-2027
python fantagent.py analyze Napoli --season 2026-2027 --formation 4-3-3
python fantagent.py analyze Napoli --season 2026-2027 --save-prediction
python fantagent.py analyze Napoli --season 2026-2027 --json
```

## Calendario: `fixtures`

Opzioni: `--season TEXT`, `--scope club|national|all`, `--limit INTEGER`
(predefinito `20`).

```bash
python fantagent.py fixtures Napoli --season 2026-2027
python fantagent.py fixtures Napoli --scope club --limit 10
```

## Storico previsioni: `prediction-history`

Opzioni: `--player TEXT`, `--season TEXT`, `--limit INTEGER`
(predefinito `30`).

```bash
python fantagent.py prediction-history Napoli
python fantagent.py prediction-history Napoli --season 2026-2027
python fantagent.py prediction-history Napoli --player Politano
```

## Valutazione previsioni: `evaluate-predictions`

Confronta uno snapshot salvato con la formazione realmente schierata.

```bash
python fantagent.py evaluate-predictions RUN_ID
python fantagent.py evaluate-predictions 6
```

### `evaluate-ready`

Individua automaticamente i run associati a partite concluse e con formazione
reale disponibile. Senza `--apply` mostra soltanto l'anteprima; con `--apply`
calcola e salva copertura, accuratezza e Brier score.

```bash
python fantagent.py evaluate-ready --season 2026-2027
python fantagent.py evaluate-ready --team Napoli --season 2026-2027 --apply
```

Opzioni:

- `--team TEXT` e `--season TEXT`.
- `--min-appearances INTEGER`: minimo record reali richiesti, predefinito `11`.
- `--apply`: salva le valutazioni.
- `--force`: ricalcola valutazioni esistenti; richiede `--apply`.
- `--json`: output strutturato.

### `prediction-metrics`

Aggrega le valutazioni già salvate usando medie pesate per il numero di
giocatori valutati.

```bash
python fantagent.py prediction-metrics
python fantagent.py prediction-metrics --team Napoli --season 2026-2027
python fantagent.py prediction-metrics --team Napoli --last 10 --details
python fantagent.py prediction-metrics --model-version starter-v2 --json
```

Filtri disponibili: `--team`, `--season`, `--model-version` e `--last`.
`--details` mostra i singoli run; `--json` produce un output strutturato.

### `compare-models`

Confronta le versioni esclusivamente sulle partite che hanno una valutazione
per tutti i modelli selezionati. Il modello con Brier score più basso è
indicato come migliore sul campione comune.

```bash
python fantagent.py compare-models --team Napoli --season 2026-2027
python fantagent.py compare-models --team Napoli --season 2026-2027 \
  --baseline starter-v1 --candidate starter-v2
python fantagent.py compare-models --team Napoli --details
python fantagent.py compare-models --json
```

`--baseline` e `--candidate` devono essere specificati insieme. Senza questi
filtri vengono confrontate tutte le versioni trovate.

### `snapshot-ready`

Individua le partite imminenti e prepara uno snapshot per ogni squadra presente
nel database. L'anteprima è la modalità predefinita; `--apply` salva soltanto
gli snapshot mancanti per la stessa squadra, partita e versione del modello.

```bash
python fantagent.py snapshot-ready --season 2026-2027
python fantagent.py snapshot-ready --team Napoli --within-hours 240
python fantagent.py snapshot-ready --season 2026-2027 --within-hours 72 --apply
python fantagent.py snapshot-ready --season 2026-2027 --json
```

Il comando è pensato per essere eseguito periodicamente, per esempio ogni
giorno. Le partite senza un orario valido e le squadre non ancora importate
vengono ignorate.

### `prediction-cycle`

Esegue in un solo passaggio il ciclo operativo:

1. controlla la freschezza di rosa e infortuni;
2. trova o genera gli snapshot delle partite imminenti;
3. trova o salva le valutazioni delle partite concluse;
4. mostra le metriche aggregate aggiornate.

Senza `--apply` tutte le operazioni rimangono in anteprima.

```bash
python fantagent.py prediction-cycle --season 2026-2027
python fantagent.py prediction-cycle --team Napoli --within-hours 240
python fantagent.py prediction-cycle --season 2026-2027 --apply
python fantagent.py prediction-cycle --season 2026-2027 --max-age-days 3 --apply
python fantagent.py prediction-cycle --season 2026-2027 --allow-stale --apply
python fantagent.py prediction-cycle --season 2026-2027 --json
```

Opzioni: `--team`, `--season`, `--within-hours`, `--min-appearances`,
`--max-age-days`, `--require-fresh/--allow-stale`, `--apply` e `--json`.

Le esecuzioni con `--apply` usano un lock esclusivo: un secondo ciclo avviato
contemporaneamente viene rifiutato. Il lock di un processo terminato viene
riconosciuto e rimosso automaticamente.

Per impostazione predefinita `--apply` viene bloccato se la rosa o i controlli
infortuni delle squadre coinvolte superano i 7 giorni. `--allow-stale` è una
deroga esplicita e non modifica i dati raccolti.

### `data-freshness`

Controlla separatamente data dell'ultima rosa, copertura e data dei controlli
infortuni:

```bash
python fantagent.py data-freshness Napoli
python fantagent.py data-freshness Napoli --max-age-days 3
python fantagent.py data-freshness Napoli --json
```

### `prediction-cycle-history`

Mostra lo storico persistente delle esecuzioni reali del ciclo, inclusi stato,
durata, parametri, conteggi ed errore.

```bash
python fantagent.py prediction-cycle-history
python fantagent.py prediction-cycle-history --limit 50
python fantagent.py prediction-cycle-history --json
```

Per una pianificazione giornaliera si può eseguire:

```bash
python fantagent.py prediction-cycle --season 2026-2027 --apply
```

## Timer automatico `systemd`

Il progetto include un servizio utente e un timer giornaliero. L'installazione
sostituisce automaticamente il percorso del progetto, ricarica `systemd` e
attiva il timer:

```bash
bash scripts/install_prediction_timer.sh
```

Il ciclo viene eseguito ogni giorno alle 06:00, con un ritardo casuale massimo
di 10 minuti. `Persistent=true` recupera un'esecuzione saltata mentre il
computer era spento. Il comando non fissa una stagione, quindi usa tutti i
fixture imminenti salvati e non richiede modifiche annuali.

Controlli:

```bash
systemctl --user status fantagent-prediction-cycle.timer
systemctl --user list-timers fantagent-prediction-cycle.timer
journalctl --user-unit=fantagent-prediction-cycle.service --no-pager -n 100
python fantagent.py prediction-cycle-history
```

Rimozione:

```bash
bash scripts/uninstall_prediction_timer.sh
```

## Controlli tecnici

### `audit`

```bash
python fantagent.py audit TEAM [--season TEXT] [--json]
python fantagent.py audit Napoli --season 2026-2027
python fantagent.py audit Napoli --json
```

### `doctor`

```bash
python fantagent.py doctor
python fantagent.py doctor --json
```

## Flussi consigliati

### Prima configurazione

```bash
python -m app.database.migrate
python fantagent.py doctor
python fantagent.py collect Napoli
python fantagent.py tactical-roles Napoli --collect
```

### Aggiornamento completo

```bash
python fantagent.py collect Napoli --player-matches --injuries
python fantagent.py tactical-roles Napoli --collect
python fantagent.py audit Napoli
python fantagent.py analyze Napoli --season 2026-2027 --formation 4-3-3
```

### Preparazione della prossima partita

```bash
python fantagent.py fixtures Napoli --season 2026-2027
python fantagent.py injuries Napoli --active-only
python fantagent.py availability Napoli --active-only
python fantagent.py schedule-load Napoli --season 2026-2027
python fantagent.py analyze Napoli --season 2026-2027 --save-prediction
```

### Sole amichevoli estive

```bash
python fantagent.py collect Napoli --player-matches --season 2026-2027 --friendlies-only
python fantagent.py summary Napoli --season 2026-2027 --friendlies-only --sort starts
python fantagent.py lineup Napoli --season 2026-2027 --friendlies-only
```

### Club e nazionale separati

```bash
python fantagent.py summary Napoli --scope club
python fantagent.py summary Napoli --scope national
python fantagent.py matches Napoli --player Politano --scope national
```

## Comandi di sviluppo

```bash
# Migrazioni database
python -m app.database.migrate

# Suite di test offline
python offline_test_suite.py
```

## Dashboard web locale

```bash
python fantagent.py web
```

URL principali:

- dashboard: `http://127.0.0.1:8000`;
- API OpenAPI: `http://127.0.0.1:8000/docs`;
- stato servizio: `http://127.0.0.1:8000/api/health`.

Opzioni:

```bash
python fantagent.py web --host 0.0.0.0 --port 8000
python fantagent.py web --reload
```

La sezione Importazioni può avviare i job Diretta e SofaScore in background.
I comandi sono selezionati da una allowlist server-side; output e stato sono
consultabili dalla pagina tramite polling.

La sezione Statistiche riproduce i filtri di `summary` e `matches`, separa
club e nazionale, partite ufficiali e amichevoli, intervalli di date e
ordinamenti. Ogni nome apre il profilo del giocatore con aggregato stagionale,
dettaglio gara, infortuni e statistiche avanzate SofaScore.

La sezione Strumenti espone l'intero catalogo operativo documentato in questo
file. Il comando e le opzioni vengono trasformati in una lista di argomenti,
mai in una stringa shell, e il risultato è consultabile nei log dei job.

## Retention locale e nuove viste web

Gli aggiornamenti avviati dalla dashboard applicano automaticamente una
retention locale di 4 giorni. Vengono eliminati soltanto log dei job, catture
di rete e file temporanei di debug riconosciuti; checkpoint, database, sorgenti
e documentazione non vengono mai inclusi nella pulizia.

La pagina **Statistiche** include anche:

- riepilogo con nuovo acquisto, provenienza e partite saltate per motivo;
- filtro per ruolo e ordinamento portieri, difensori, centrocampisti, attaccanti;
- partite stagionali cliccabili con dettaglio dei giocatori;
- calendario delle prossime partite.

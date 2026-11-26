# API-Football: dati importati e copertura frontend

Aggiornato: 17/11/2026 10:15 CET.

## Stato dell’importazione

Ultimo import completo: **completed**. Richieste del processo: 4491; quota residua all’ultimo aggiornamento: 1057.

Quota verificata presso il provider: **6877 / 7500 richieste**, residue **623** (2026-11-17T09:02:30.476278+00:00).

Rose attuali confermate per ID: 584 calciatori riattivati e 3 squadre correnti allineate, con audit SQL. 25 profili della rosa restano senza collegamento locale certo; i dati API sono archiviati. Le rose della stagione precedente non riattivano giocatori.

Statistiche SofaScore rimosse dal database operativo dopo backup verificato: /home/antonellofederico/projects/FantAgent/data/provider_backups/sofascore-20261117T090630Z-d0fe341c.jsonl.gz. Le differenze del vecchio calendario 2025–2026 (275 riferimenti non coincidenti per data/squadre) restano documentate nell’archivio; i dati operativi adottano le 380 gare ufficiali API-Football.

Collaudo HTTP: 8 / 8 richieste riuscite; verificati Basic, Premium, admin, le due stagioni e Analisi. Forma Serie A: 7 righe Basic, 40 per pagina Premium su 395 disponibili. Suite finale: 362 test passati e 30 subtest; warning delle dipendenze presenti.

Ambito: Serie A, stagione attuale 2026–2027 e precedente 2025–2026. I conteggi sono fotografie del database al momento indicato; una gara programmata non equivale a una gara con statistiche.

| Stagione | Calendario | Gare con statistiche | Presenze registrate | Calciatori distinti | Formazioni confermate |
|---|---:|---:|---:|---:|---:|
| 2026-2027 | 380 | 110 | 5268 | 665 | 220 |
| 2025-2026 | 380 | 380 | 17776 | 773 | 760 |

I conteggi dei dataset sono record JSON: una rosa vale un gruppo squadra; i trasferimenti sono gruppi giocatore/club e possono contenere piu movimenti. Le presenze registrate includono anche panchine: i minuti positivi sono contati separatamente nell’inventario JSON. Nessuna chiave API o informazione degli utenti è inclusa negli allegati.

## Dati disponibili e utilizzo nel sito

| Dati | 2026-2027 | 2025-2026 | Frontend attuale |
|---|---:|---:|---|
| Allenatori e carriera | 51 | 50 | DB |
| Calendario e risultati | 380 | 380 | Si: calendario e partite |
| Referto completo della partita | 110 | 380 | Parziale: statistiche calciatori e formazioni |
| Eventi, minuti, cartellini, sostituzioni | 1824 | 6115 | DB: eventi ufficiali non collegati alla timeline FE |
| Statistiche squadra per tempi | 220 | 760 | DB |
| Statistiche squadra per partita | 220 | 760 | DB |
| Infortuni associati alle partite | 1243 | 3030 | DB: nessuna attivazione automatica di indisponibilita |
| Campionato e copertura | 1 | 1 | DB |
| Profili e dati anagrafici | 688 | 1015 | Parziale: nome; dettagli anagrafici solo DB |
| Aggregati stagionali calciatore | 655 | 876 | Parziale: storico esterno e dati base |
| Stagioni disponibili per giocatore | 1012 | 1016 | DB |
| Squadre in carriera | 7588 | 6866 | DB |
| Previsioni del provider | 270 | 0 | DB: non usate per addestramento o calibrazione |
| Periodi di indisponibilita in carriera | 4831 | 3215 | DB |
| Rosa attuale del provider | 20 | 20 | Parziale: conferma rosa attiva per ID; dettagli API solo DB |
| Classifica ufficiale | 20 | 20 | DB |
| Squadre, stemmi e stadi | 20 | 20 | Parziale: identita squadra |
| Aggregati stagionali squadra | 20 | 20 | DB: vista SQL disponibile |
| Classifica assist ufficiale | 20 | 20 | DB |
| Classifica espulsioni | 20 | 20 | DB |
| Classifica marcatori ufficiale | 20 | 20 | DB |
| Classifica ammonizioni | 20 | 20 | DB |
| Trasferimenti ufficiali (gruppi giocatore/club) | 6930 | 7066 | DB: pagina trasferimenti usa le evidenze locali |
| Trofei in carriera | 11540 | 7381 | DB |

**DB** indica dati conservati e interrogabili, senza una nuova pagina o colonna frontend dedicata. Le viste SQL `api_football_team_season_statistics` e `api_football_player_season_statistics` espongono i principali aggregati; il JSONB conserva i campi aggiuntivi. Le viste `api_football_match_team_metrics` e `api_football_match_events` espongono metriche per periodo ed eventi senza duplicare il tempo pieno.

## Cosa si vede gia

- Statistiche, dettagli partita e aggregati: minuti, gol, assist, voto, passaggi tentati e chiave, tiri e tiri in porta, contrasti, intercetti, duelli vinti, parate, dribbling e falli quando disponibili.
- Analisi e Forma: formazioni/titolarita osservate, frequenza d’impiego, rendimento e copertura; i punteggi del sito rimangono distinti dalle previsioni del provider.
- Fantacalcio.it: quotazioni, voti e variazioni mantengono la loro fonte. Affari e scenari QA combinano i dati secondo gli algoritmi gia documentati.
- I limiti Basic/Premium restano applicati anche dopo l’importazione; amministratore senza anteprima ridotta.

## Limiti e significato dei campi

- Nel campione importato sono presenti xG squadra (`expected_goals`), gol prevenuti, possesso, corner, fuorigioco, passaggi accurati e statistiche per primo/secondo tempo. Questi dati sono interrogabili nel DB e non hanno ancora colonne o pagine dedicate nel frontend.
- NULL significa non disponibile, mentre zero rimane zero. Il CSV distingue campi presenti da campi valorizzati, senza inventare metriche mancanti.
- Rose e dati anagrafici sono `current_snapshot`: anche dentro il contesto 2025–2026 non descrivono automaticamente la rosa o l’eta di allora. Dati di carriera sono etichettati `career`.
- Le previsioni recuperate oggi sono fotografie attuali: non costituiscono previsioni storiche valide per backtest.
- `dribbles.past` indica quante volte il giocatore e stato superato: non viene tradotto in palle perse. La precisione passaggi grezza e conservata senza inventare passaggi completati.
- Tocchi, conduzioni, recuperi e altre colonne senza un equivalente nella risposta restano mancanti. La presenza di una colonna nel sito non garantisce che il provider la alimenti.
- Le sezioni infortuni e trasferimenti ufficiali appena archiviate non modificano automaticamente indisponibilita, appartenenza attuale.

## Richieste non riuscite o senza dati

| Endpoint | Esito | Richieste conservate | Record restituiti |
|---|---|---:|---:|
| coachs | empty | 1 | 0 |
| players/seasons | empty | 17 | 0 |
| players/teams | empty | 17 | 0 |
| sidelined | empty | 424 | 0 |
| trophies | empty | 305 | 0 |

## Prossime integrazioni frontend

1. Scheda squadra: xG, gol prevenuti, possesso, corner, casa/trasferta e distribuzioni per tempo.
2. Centro partita: eventi ufficiali, cartellini e sostituzioni con minuti e statistiche delle due squadre.
3. Scheda calciatore: profilo completo, dati stagionali aggiuntivi, storico trasferimenti e indisponibilita con date e fonte.
4. Confronto fra le due stagioni usando identita API e campioni comparabili; indicatori predittivi soltanto dopo validazione.

## Allegati e ripresa

- [Catalogo completo dei campi](api-football-fields-2026-11-17.csv): percorso JSON, tipi, copertura e classificazione frontend per ciascuna stagione.
- [Inventario verificabile](api-football-inventory-2026-11-17.json): conteggi, esito dei processi, cache e sezioni da riprendere.

```bash
.venv/bin/python import_api_football_full.py --season 2026-2027 --season 2025-2026
.venv/bin/python generate_api_football_report.py
```

Per completare solo i profili usare anche `--profiles-only`. Per nuove giornate usare il comando delta `fantagent.py collect-api-football-league` della stagione attuale.

Il primo comando riprende usando la cache persistente; `--refresh` richiede esplicitamente nuovi scarichi. A quota esaurita il processo conserva l’avanzamento. Il generatore del report non effettua chiamate API.

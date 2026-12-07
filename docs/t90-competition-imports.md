# Import dati dei campionati esteri

La prima acquisizione Premier League 2026/27 usa API-Football (campionato 39).
I dati esteri sono conservati in un archivio separato. Il gioco Premier usa ora lo schema dedicato t90_premier_game, con account condivisi e identità del provider; i lettori Serie A restano invariati.

## Esecuzione e ripresa

Applicare tutte le migrazioni pendenti (069..074) con il comando ordinario del progetto, quindi:

    .venv/bin/python import_t90_competition.py --competition premier-league --season 2026-2027

Ripetere lo stesso comando dopo un’interruzione: le risposte complete e ancora valide vengono riutilizzate.
Le risposte con dettagli partita incompleti vengono ricontrollate. La cache conserva i dettagli completi
delle partite concluse da oltre sette giorni; calendario/classifica/indisponibilità scadono dopo un’ora,
statistiche stagionali dopo sei ore e rose attuali dopo un giorno.
Per rileggere anche dati ancora validi usare esplicitamente --refresh.

Inventario senza richieste al provider:

    .venv/bin/python import_t90_competition.py --competition premier-league --season 2026-2027 --status

Il tetto del singolo avvio è 1000 richieste, configurabile con --max-requests.
Resta sempre valido il limite globale di 7500 richieste al giorno, condiviso con la Serie A e con gli altri processi.
Il lock è condiviso con l’import completo esistente per evitare due import massivi concorrenti.
Quote esaurite producono quota_paused, non completed.
La CLI registra il risultato in data/api_football_checkpoints/premier-league-2026-2027-last-result.json.

## Dati acquisiti

- Metadati del campionato e copertura effettiva della stagione.
- Squadre e calendario completo, comprese le partite future.
- Partite concluse: eventi, formazioni, statistiche di squadra e righe statistiche dei calciatori.
- Statistiche stagionali e profili, con filtro rigoroso su campionato e anno.
- Rose attuali, indicate come current_snapshot: non vengono presentate come rose storiche.
- Anagrafiche complete anche per i membri delle rose senza statistiche stagionali.
- Classifica, marcatori, assist, cartellini e segnalazioni di indisponibilità legate alle singole partite.
  Queste ultime sono storico di segnalazioni, non un conteggio di infortuni ancora attivi.

Le identità sono gli ID del provider: nomi abbreviati o caratteri speciali non creano nuovi calciatori
e non provocano associazioni per somiglianza con persone diverse.
I trasferimenti possono produrre più righe stagionali per lo stesso giocatore in squadre diverse.

## Isolamento e limiti della prima fase

La migrazione 069 aggiunge solo t90_competition_responses, t90_competition_datasets e t90_competition_import_runs.
Non vengono scritti i teams, players, matches, appearances, listini, rose fantasy o dati API-Football della Serie A. Dopo import completato, i derivati Premier vengono aggiornati e il catalogo viene sincronizzato nelle proprie tabelle di gioco.
Le nuove tabelle non invalidano i risultati derivati della Serie A e i vecchi lettori non le interrogano.

Lo schema include anche l’identificativo 140 per la Liga, ma questa esecuzione importa solo la Premier.
La vista Premier di /T90Leagues usa ora dati e leghe reali; la demo resta esplicita con mode=demo. Il listino 0.2 è sperimentale e i VT90 sono provvisori. Il rating del provider non viene rinominato VT90; nessun voto ufficiale viene pubblicato e il calcolo finale delle leghe attende il flusso di validazione Premier. Vedere docs/t90-quotation-preview.md.

Verifiche automatiche: test_t90_competition_import.py e test_api_football_quota.py.
Report della prima acquisizione: reports/premier-import-2026-12-07.json.
Documentazione del provider: https://www.api-football.com/documentation_v3.

# Tutte le competizioni, assenze e bonus — 17 novembre 2026

Applicazione locale aggiornata: http://127.0.0.1:8000/app. Interventi approvati dall'utente: importare anche coppe e amichevoli, usarle nella Forma recente dove esistono statistiche, ripristinare le partite saltate e mostrare bonus/malus nella scheda, limitare i selettori alle squadre Serie A.

## Import della stagione 2026–2027

Recuperati i calendari completi delle 20 partecipanti alla Serie A tramite gli ID ufficiali API-Football. Deduplicazione per ID partita, intervallo luglio 2026–giugno 2027 e controllo che almeno una squadra appartenga al campionato selezionato. Le competizioni su anno solare sono ricercate anche nell'anno successivo quando necessario.

| Competizione | Calendario | Concluse | Con minuti e rating dei giocatori |
| --- | ---: | ---: | ---: |
| Serie A, già presente | 380 | 110 | 110 |
| Coppa Italia | 27 | 19 | 19 |
| Champions League | 32 | 16 | 16 |
| Europa League | 16 | 8 | 8 |
| Conference League | 8 | 5 | 5 |
| Amichevoli per club | 105 | 104 | 0 |
| Como Cup | 3 | 3 | 0 |
| Supercoppa | 1 | 0 | 0 |

Aggiunte **192 partite di calendario, di cui 155 concluse**. Acquisiti tabellini, eventi, formazioni, statistiche individuali e per squadra/per tempo quando presenti nella risposta. I record conservano l'ID della competizione effettiva. Le avversarie e i loro dati restano nel database senza entrare nei selettori Serie A.

L'import finale è completato con zero errori di richiesta. Le 107 segnalazioni di copertura sono conservate separatamente: 89 gare con presenze/formazioni parziali e 18 senza formazioni. Sono dati mancanti del fornitore, non richieste saltate. Per le 104 amichevoli e le tre gare Como Cup non sono arrivati minuti/rating individuali: non è possibile ricavarne un indice di forma affidabile. La [documentazione API-Football](https://www.api-football.com/documentation_v3) precisa che la copertura delle amichevoli varia per partita.

La fase conclusiva dell'import ha usato 162 richieste e 22 risposte dalla cache; questo contatore non include la ricognizione iniziale e l'arricchimento precedente dei nuovi profili. Quota residua indicata dall'ultima risposta di questa fase: 243 richieste. Nessuna chiave o risposta account è inclusa negli archivi calcistici.

## Forma recente e aggiornamenti successivi

Default: ultime tre gare contro le tre precedenti, su tutte le competizioni coperte. Filtri disponibili: tutte, solo ufficiali, solo Serie A. Il confronto adattivo con poche gare resta attivo. Le gare prive di statistiche individuali restano nel calendario ma sono escluse dall'indice: non diventano prestazioni zero. L'assenza di un singolo calciatore in una gara con statistiche dei compagni rimane invece parte della valutazione del suo impiego.

Rendimento stagionale resta specifico della Serie A. I risultati sono salvati con modello/cache v4: 30 varianti principali pronte, incluse tutte le 20 analisi, coda vuota. La preparazione avviene dopo gli import; i filtri consultano gli snapshot, senza chiamare il provider. Il comando amministrativo Aggiorna tutto esegue ora anche l'aggiornamento incrementale di coppe e amichevoli.

## Scheda del calciatore

Conservata l'impostazione grafica della scheda. Dopo i KPI del rendimento compare Impiego e assenze, con partite saltate, infortunio, squalifica, scelta tecnica/panchina, non convocato e gare da verificare. Il filtro competizione aggiorna insieme riepiloghi e lista.

La lista comprende anche le gare senza presenza. Motivi ricavati da segnalazioni per partita, episodi datati e convocazioni; una panchina inutilizzata è distinta dalla mancata convocazione. Senza dati sufficienti la presenza rimane da verificare e non viene conteggiata come assenza confermata. Considerati trasferimenti e rientri, incluse presenze nella stagione precedente per superare vecchi episodi ancora aperti. Una squalifica di Serie A non viene applicata automaticamente alle coppe.

Nella riga della partita: titolare/subentrato, minuti disponibili e icone con quantità per gol, assist, gol su rigore, rigori parati, autogol e gol subiti del portiere. Ogni icona ha descrizione accessibile. I rigori segnati sono indicati come dettaglio dei gol totali. Nessun bonus viene inventato per valori mancanti. Il dettaglio espandibile rimane disponibile.

I dati API sono prioritari nel calendario completo; le righe storiche delle altre fonti restano nell'archivio separato, senza doppio conteggio. Uniformate le etichette delle competizioni nella scheda.

## Selettori, verifiche ed evidenze

`/api/teams` restituisce solo le 20 partecipanti della stagione selezionata, con `is_serie_a=true`. Usa l'appartenenza ricavata dal calendario e non il campo storico incompleto Team.league. Aggiornati anche selettori di probabili formazioni, trasferimenti, ruoli tattici e dettaglio statistiche.

**436 test e 30 subtest superati**. Compilazione Python, sintassi JS, HTTP e controlli Chromium su Premium desktop e Basic/admin mobile. Verificati 20 club, filtri, righe non giocate, contatori, icone prima dell'espansione, apertura dei dettagli e assenza di errori JS/overflow documento.

Evidenze: [inventario e copertura](all-competitions-inventory-2026-11-17.json), [HTTP](all-competitions-http-2026-11-17.json), [browser](all-competitions-browser-2026-11-17.json), [risultati preparati](all-competitions-preparation-2026-11-17.json).

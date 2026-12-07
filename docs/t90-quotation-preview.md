# T90 Leagues: quotazioni sperimentali e gioco Premier

## Stato al 7 dicembre 2026

Premier League utilizza l'archivio reale isolato: 625 calciatori, 20 squadre e 380 partite.
Sono attive creazione leghe Classic, rose, assegnazioni, formazioni, calendario Berger e mercato listone.
Liga resta demo; la demo Premier resta disponibile con mode=demo.

I VT90 Premier sono provvisori: stessa funzione calcola_vt90 e stessi pesi vt90_v4.2,
alimentati dai dati API-Football. Non viene rinominato il rating editoriale del provider.
SofaScore avanzato e il flusso di revisione/pubblicazione Premier non sono ancora collegati.
Il calcolo definitivo delle leghe Premier è quindi bloccato; nessuna pubblicazione ufficiale è simulata.
Mantra non è selezionabile per Premier: le posizioni generiche del provider non sono ruoli Mantra.

## Modello prezzi 0.2

Il motore t90-price-preview-0.2 si applica esclusivamente a T90Leagues.
Le quotazioni sperimentali sono utilizzate nelle leghe Premier di prova; non sono un modello calibrato per la produzione.
Algoritmi, previsioni, listini importati e prezzi di acquisto delle leghe Serie A preesistenti restano invariati.

| Componente | Regola |
|---|---|
| Prestazione movimento | FVT90, ponderato per minuti; bonus già compresi |
| Prestazione portieri | VT90 puro, senza ulteriore malus per i gol subiti |
| Stabilizzazione | 270 minuti equivalenti a voto 6 |
| Rendimento | 70% stagione, 30% ultime tre partite della squadra |
| Impiego | 60% quota minuti stagionale, 40% quota ultime tre |
| Scala movimento | Scala precedente moltiplicata per 41/59 sopra il minimo 1 |
| Fascia di riferimento | Haaland 42; 60 è il tetto strutturale, anche per modifiche manuali |
| Crescita eccezionale | Termine aggiuntivo 8 * max(0, FVT90 stagionale stabilizzato - 9) * sqrt(impiego) |
| Portieri | Scala 1..25 con base di impiego, qualità VT90 e frequenza di porta inviolata nota |
| Budget lega | Non modifica il listino comune del campionato |

Formula movimento: qualità = clamp((FV stabilizzato - 5) / 3, 0, 1);
forza = 0.7 * qualità stagione + 0.3 * qualità recente.
Prezzo = round(1 + (base ruolo - 1) * 41/59 * (forza * sqrt(impiego))^1.5
+ crescita eccezionale), limitato a 1..60. Basi ruolo: D30, C40, A60.

Formula portieri: qualità = clamp((VT90 stabilizzato - 5) / 2, 0, 1).
Forza = 0.35 + 0.5 * (0.7 * qualità stagione + 0.3 * qualità recente)
+ 0.15 * frequenza porte inviolate, quando nota.
Prezzo = round(1 + 24 * (forza * sqrt(impiego))^1.5).
La frequenza considera solo presenze da almeno 60 minuti con gol subiti disponibili.
Parate e rigori parati sono già nel VT90; non vengono conteggiati nuovamente.

Esempi ricalcolati: Erling Haaland 42, Bart Verbruggen 19 (prima 7),
Gianluigi Donnarumma 15 (prima 2). I nomi usano primo nome e cognome pubblicato,
preservando cognomi composti.

## Confronto Serie A

Quotazioni e Gestione quotazioni sono disponibili anche nel menu Serie A di T90Leagues.
L'adattatore legge listino importato, identità già associate, calendario e VT90 già calcolati,
senza aggiornare l'archivio storico o ricalcolare i voti originali.
Il prezzo importato è un riferimento visuale e non un input del modello.
L'identità del listino sperimentale Serie A è l'ID esterno del listone;
per Premier è l'ID API-Football, sempre separato per campionato e stagione.

Risultato attuale: 607 righe, 527 confrontabili, errore assoluto medio 2.86 crediti,
328 entro 2 crediti; 80 identità ancora da associare hanno prezzo modello nullo.
Donyell Malen: modello 34, listino importato 42; resta un caso utile per la taratura.
Il confronto fotografa il listino attuale, non misura una previsione cronologica.
Lo storico comprende 21 importazioni su 17 date, 607 identità e 12.298 osservazioni:
le transizioni nella stessa giornata non sono aggiornamenti settimanali indipendenti.
Calibrazione temporale e dinamica di crescita/calo settimanale restano da verificare.

## Correzioni e autorizzazioni

Gestione quotazioni è accessibile solo al SuperUser.
PATCH /api/admin/t90-leagues/{competition}/quotations/{player_id} accetta interi 1..60
(o null per ripristino), motivazione e revisione attesa. Revisione obsoleta: 409.
Audit con autore, prezzo precedente/nuovo, motivazione e data; il ricalcolo conserva le correzioni.
I test browser correggono esclusivamente copie isolate.

Il proprietario id3 è SuperUser; il commissioner è assegnato alla singola lega.
Nel nuovo ambito Premier solo il SuperUser ha accesso globale; piani Basic/Premium restano indipendenti.
La separazione dei ruoli delle vecchie API amministrative e le nuove pagine Premier
di Revisione/Pubblicazione VT90 non sono ancora completate.

## Architettura e verifiche

Migrazioni 072, 073, 074: scala prezzi, archivio t90_premier_game, vincoli di isolamento.
Gli account restano condivisi. Il motore leghe esistente viene riutilizzato con ContextVar
e search_path limitato alla transazione; i trigger hanno un percorso schema esplicito.
Le API Premier vivono sotto /api/leagues/competitions/premier-league/fantasy.
Gli ID di lega non possono attraversare Serie A/Premier. Archivio assente: errore 503, senza fallback.

98 test e 15 subtest passati; tre verifiche browser su schemi isolati passate:
verify_t90_connected.py, verify_premier_game.py, verify_t90_leagues.py.
Controllati autenticazione, limiti Basic, permessi, revisione prezzi, isolamento e regressioni.
Hash dei listini importati, players e teams Serie A invariati dopo ricalcolo e creazione leghe.
Dettagli leghe: docs/t90-premier-test-leagues.md.

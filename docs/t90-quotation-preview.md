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

Risultato attuale: 607 righe, 527 confrontabili, errore assoluto medio 2.71 crediti,
334 entro 2 crediti; 80 identità ancora da associare hanno prezzo modello nullo.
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

## Correzione lettura identità e ordinamento — 7 dicembre

Le colonne Prezzo di prova, Modello, Listino importato, Scostamento e Minuti sono ordinabili
in entrambe le direzioni nelle viste Quotazioni e Gestione quotazioni; frecce e aria-sort
indicano la direzione. Ordinamento numerico in memoria, valori mancanti sempre in fondo,
filtri e pulsanti di correzione conservati, nessuna richiesta aggiuntiva a ogni clic.

L'adattatore Serie A ora riutilizza le identità confermate e i collegamenti con prove ripetute
delle partite già impiegati dal lettore voti delle leghe. Prima confrontava solo gli ID locali
del listino con quelli delle statistiche: alcune identità distinte della stessa persona non si
incontravano e il minimo 1 derivava da zero minuti letti. Nessun merge o collegamento fuzzy nuovo.
Deduplicazione per calciatore/partita a migliore copertura; alias ambigui non assegnati automaticamente.
Bremer e gli altri nomi pubblici singoli restano riconoscibili; Manu Koné usa il nome già confermato.

Recuperati i dati di 19 calciatori. Højlund 1→14 (960 minuti), Bremer 1→12 (1260),
Koné 1→10 (657), Skorupski 1→16 (1080). Report reports/t90-quotation-identity-fix-2026-12-07.json.
Nessun altro prezzo modello 1 con listino importato almeno 10 dopo questa correzione.
Formula 0.2 invariata; nessuna scrittura ai listini o alle identità preesistenti.

Gli scostamenti rimasti richiedono taratura, non correzioni manuali per far coincidere i numeri:
Varela 39/23, De Ketelaere 29/17, Malen 34/42, Lautaro 23/33, Paz 22/30 (modello/importato).
La qualità movimento viene saturata a FVT90 8: Varela e Malen sono vicini al massimo di qualità,
poi il maggior impiego di Varela pesa molto. Lautaro ha 507 minuti letti in Serie A, con 7 voti validi.
Paz subisce anche la scala C proporzionalmente compressa (base ordinaria circa 28 invece di 42 per A).
Il modello non usa il prezzo iniziale o l'evoluzione storica del listino importato:
il confronto attuale non prova che replichi tale dinamica, soprattutto sui calciatori più costosi.

Verifiche aggiuntive: 14 test e 5 subtest passati; browser Serie A/Premier con tutti i cinque ordinamenti
nelle due direzioni, valori mancanti, scostamenti negativi e attivazione da tastiera.

## Studio dei prezzi iniziali e proposta di due motori — 7 dicembre

Richiesta utente: usare i prezzi iniziali come riferimento per capire la valutazione prima della stagione;
tenere distinti prezzo di ingresso e variazioni per giornata. Considerare squadra, titolarità attesa,
concorrenza nella rosa e campionato di provenienza per i nuovi acquisti.
Nessuna modifica alla formula attiva, ai prezzi, alle leghe o ad Analisi Tattica90 in questa fase.

Studio riproducibile, solo letture e dati locali:

    .venv/bin/python tools/analyze_t90_initial_prices.py

Report: reports/t90-initial-price-study-2026-12-07.json e .csv.
Controllo hash dei listini importati e prezzi T90 prima/dopo: invariati.
607 valori iniziali presenti e stabili in tutte le importazioni. Il campione pre-campionato contiene
519 persone (snapshot 8/17 agosto, prima della prima gara Serie A del 22 agosto).
88 entrati nel listone dopo il via sono esclusi da questa prima ricostruzione.
380 gare precedenti riconosciute tramite gli ID esatti API-Football e identità partite esistenti;
367 persone con statistiche Serie A 2025/26, 337 con VT90 precedente.
Nessun voto, gol, assist o probabilità di titolarità delle 13 giornate attuali entra nelle caratteristiche.
Le statistiche sportive sono antecedenti al via, ma importate successivamente: ricostruzione retrospettiva,
non prova che disponessimo delle stesse informazioni archiviate ad agosto.

Confronto esplorativo con cinque gruppi esterni e tre interni per regolarizzazione Ridge.
La stessa identità non passa da training a validazione; mediane e standardizzazione sono apprese solo
sul campione di training. Selezione: metà errore complessivo e metà errore sui prezzi iniziali >=15,
così la numerosità dei calciatori economici non nasconde gli errori sui più costosi.

| Candidato | MAE iniziale | MAE sui 45 prezzi >=15 |
|---|---:|---:|
| Mediana per ruolo | 3.657 | 14.667 |
| Ruolo, squadra e età | 3.667 | 10.933 |
| Ruolo e rendimento precedente | 2.553 | 5.889 |
| Rendimento precedente più contesto squadra/concorrenza | 2.640 | 6.044 |

Aggiungere le proxy disponibili per il contesto non migliora automaticamente questo test:
la classifica precedente e i minuti dei concorrenti non sostituiscono le vere aspettative estive.
Non sono archiviate probabilità iniziali di titolarità o gerarchie tattiche iniziali.
Le statistiche stagionali complete e verificate di provenienza estera non sono coperte da questo campione,
anche se l'app possiede apparizioni/storici parziali esteri. I mancanti rimangono segnalati;
non assumere che un nuovo arrivato senza storico Serie A sia scarso.
Una sola stagione di etichette: coefficienti e famiglia vincente sono esplorativi, senza verifica
indipendente su una seconda stagione o su Premier/Liga. Non dichiarare ricostruito l'algoritmo proprietario.

### Campionato di provenienza già disponibile in Analisi Tattica90

Il router fantacalcio_squad_routes usa FantacalcioStrategicSquadService v13 (modello v4.4),
che eredita _league_factor da fantacalcio_squad_service_v10.py.
Il fattore corregge il punteggio storico; non è un moltiplicatore del prezzo.

| Gruppo esistente | Fattore |
|---|---:|
| Premier League | 1.10 |
| Serie A, Liga, Bundesliga, Ligue 1 | 1.00 |
| Eredivisie, Liga Portugal e altri intermedi riconosciuti | 0.90 |
| Serie B e seconde divisioni riconosciute | 0.80 |
| Altri non classificati | 0.70 |
| Giovanili riconosciute | 0.60 |

Sono euristiche manuali, non coefficienti stimati dalle quotazioni iniziali.
L'ordinamento proposto dall'utente Premier > Liga/Bundesliga > Ligue 1 > minori va verificato
e introdurrebbe una distinzione oggi assente. Per il nuovo motore preferire ID del campionato e paese,
evitando classificazioni per semplici sottostringhe (es. Bundesliga austriaca o Premier di altri paesi).
Per i tre campionati usare un adattamento origine/destinazione: il rendimento di provenienza viene
corretto prima della valutazione, senza un bonus fisso al prezzo per qualunque calciatore proveniente
dall'Inghilterra. Non modificare la logica della vecchia Analisi Tattica90.

### Proposta architetturale, ancora da applicare

1. Prezzo iniziale o di ingresso: qualità storica per ruolo, produzione attesa rapportata al campionato,
   squadra di arrivo, minuti attesi, gerarchie/concorrenza, età e affidabilità dei dati.
   Minuti attesi derivati da probabilità di partire titolare e probabilità di subentrare:
   non moltiplicare nuovamente per titolarità dopo averla già incorporata nei minuti.
   Quote iniziali Serie A sono etichette di calibrazione; per Premier/Liga occorre lo storico locale,
   non copiare il prezzo italiano né assegnare 1 quando manca il campione.
2. Variazione a giornata: parte dal prezzo precedente, conserva il riferimento iniziale e aggiorna le
   aspettative con rendimento, minuti, bonus e cambi di ruolo nella squadra. Segnale graduale con
   limiti alle oscillazioni e un solo aggiornamento idempotente per campionato/stagione/giornata/modello.
   Un rilancio dell'import non deve applicare due volte lo stesso incremento.
   I giovani economici che conquistano spazio devono poter crescere anche molto in percentuale.
   Valutare i parametri usando le transizioni temporali certificate; non trattare snapshot ripetuti
   nello stesso giorno come giornate diverse.

Esempi dei bersagli distinti: Varela iniziale 3, attuale importato 23; Malen 34→42; Paz 30→30.
Il nuovo valore iniziale viene congelato alla data d'ingresso, compresi acquisti a stagione in corso.
Questi criteri sono proposte da simulare; nessun nuovo peso settimanale o di provenienza è stato applicato.

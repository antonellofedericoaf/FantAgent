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

## Prototipo iniziale, dati economici e confronto A/B — 7 dicembre

Attivata la prova in T90Leagues Serie A/Premier, sullo stack esistente.
Nessuna Euro Mix (refuso dell'utente), migrazione a React/Next o cambiamento del sito statistico.
Liga resta demo: il motore prevede il suo ambito, ma i dati e il gioco Liga non sono attivi.

### Due prezzi e due risultati di validazione distinti

- Qt.I simulata: esperimento iniziale, con tabella e override indipendenti.
- Qt. attuale: precedente motore 0.2, ancora usato nelle leghe Premier di prova; nessun prezzo attuale modificato.
- Confronto “Iniziali A / B” in Serie A: stesse 519 persone, riferimento iniziale importato,
  A/B affiancati e differenze ΔA/ΔB ordinabili. 88 ingressi successivi restano fuori dal confronto.
- Qt.I proposta è la prova modificabile; gli override non riscrivono i numeri degli studi.

| Studio congelato | MAE iniziale | MAE sui 45 prezzi iniziali >=15 |
|---|---:|---:|
| A: ruolo e rendimento precedente | 2.553 | 5.889 |
| B: segnali ampliati e valore economico | 2.703 | 6.622 |

A è più vicino nel test complessivo; B non è promosso come miglioramento della produzione.
Nel secondo esperimento, togliendo il valore economico, MAE 2.775: il segnale economico aiuta
quel candidato, senza renderlo migliore dello studio A.
Una sola stagione e scelta esplorativa della famiglia: nessuna dimostrazione di superiorità generale.
I problemi più evidenti (es. Kolo Muani) non sono nascosti dall'errore medio dominato dai prezzi bassi.

Prezzi A/B conservati in app/config/t90_initial_experiments.json, verificati contro i rispettivi MAE.
Il modello della prova B è app/config/t90_initial_price_model.json.
Export leggibile reports/t90-initial-price-comparison-2026-12-07.csv.
Non sovrascrivere l'archivio A/B quando si prepara una prova C con dati o parametri diversi.

### Segnali della nuova prova

Statistiche precedenti, anche estere, con coefficiente origine/destinazione identificato tramite ID;
VT90 puro precedente quando già disponibile, rating provider indicato separatamente,
produzione offensiva per 90 regolarizzata verso una media di ruolo su 450 minuti,
qualità difensiva/parate, squadra e coinvolgimento nei gol quando il denominatore è disponibile,
rigori e una proxy di impiego iniziale derivata da minuti precedenti e concorrenza.
La proxy non viene presentata come probabilità estiva osservata.
Calibrazione Ridge per ruolo con validazione a cinque gruppi esterni e tre interni,
scaling/imputazione sul solo training, confronti separati sui più costosi.
Curve non lineari nelle caratteristiche e limiti generati P18/D32/C30/A35.
Override SuperUser ammesso 1..60; limite strutturale delle quotazioni attuali resta 60.

### Valore economico: una fotografia annuale, non il prezzo di trasferimento

Fonte: https://github.com/dcaribou/transfermarkt-datasets.
Archivio pubblico con players.csv.gz e player_valuations.csv.gz. Il maintainer dichiara gli aggiornamenti
fermi a luglio 2026 e le valutazioni a giugno 2026: non descriverle come valori correnti.
Usare solo la più recente valutazione con data non successiva al cutoff;
oltre 365 giorni è visibile come dato storico ma senza effetto sul prezzo.
Associazione unica per nome normalizzato e data di nascita; niente fuzzy o solo cognome.
450 abbinamenti Serie A, 417 entro la finestra; 427 abbinamenti Premier.
Confronto economico per ruolo ed età simile, con effetto massimo +/-5%; assente/vecchio è neutro.
Gli importi di un trasferimento non sono sostituiti alle valutazioni.

Dati salvati in data/t90_market_values/ con manifest SHA256 della fonte.
I file annuali 2026-2027-135.json e 2026-2027-39.json congelano valori e data;
i ricalcoli leggono questi snapshot senza nuove richieste. Restano utilizzabili senza i CSV originali.
Un nuovo anno crea un nuovo snapshot; il vecchio non viene aggiornato.
Accesso concorrente serializzato con file lock. I raw completi non entrano in Git.

Comando ripetibile, senza riscaricare file già presenti:

    .venv/bin/python tools/fetch_t90_market_snapshot.py

--refresh sostituisce solo i raw, preservando gli abbinamenti annuali congelati.

### Infortuni e rientri

Ricostruzione delle finestre di indisponibilità al cutoff. Separati infortunio attivo, rientro
entro 90 giorni da uno stop di almeno 60 giorni e informazioni incerte/non disponibili.
Non dedurre l'infortunio dal solo numero di presenze; non usare il flag injured di oggi per agosto.
Un successivo giorno effettivo di recupero non viene usato come prognosi disponibile in precedenza.
Scenari conservativi di impiego: disponibilità .8 per attivo e .9 per rientro recente;
sono ipotesi dichiarate, non stime mediche. L'effetto viene applicato una sola volta alla valutazione,
senza poter aumentare il prezzo a parità di altre condizioni.
Il dettaglio Qt.I mostra fonte/data del valore, copertura, anno, minuti, impiego stimato e stato storico.

### Recupero storico isolato e copertura dei trasferimenti

Migrazione075: t90_historical_responses, t90_historical_leagues,
t90_initial_quotations e t90_initial_quotation_changes.
Nessuna scrittura ai dati football/statistiche/rose/quotazioni originali.
API-Football per ID esatto, risposta verificata, copertura per anno e tipo di competizione.
Ammessi campionati ad anno solare conclusi; esclusi coppe e totali di stagioni non concluse al cutoff.
Cache per giocatore/anno, metadati campionato e partite di squadra riutilizzati;
quota globale 7500 e lock import condivisi.

    .venv/bin/python tools/prepare_t90_initial_history.py --competition serie-a
    .venv/bin/python tools/prepare_t90_initial_history.py --competition premier-league

La prima prova poteva riutilizzare un solo periodo Serie A di un giocatore trasferito.
Il dettaglio segnala l'ambito storico: queste righe non equivalgono sempre a un anno intero.
Per completare tutti i periodi disponibili anche quando un periodo locale esiste già:

    .venv/bin/python tools/prepare_t90_initial_history.py --competition serie-a --complete-player-year
    .venv/bin/python tools/prepare_t90_initial_history.py --competition premier-league --complete-player-year

Eseguiti entrambi. Totale preparazione2268 richieste, con una pausa al limite del singolo avvio1000
e ripresa dei giocatori già salvati; non era esaurimento del tetto giornaliero.
I dati ampliati sono pronti per un successivo studio C: A/B e le Qt.I della prova restano conservati.
Non ricalibrare o rinominare silenziosamente B usando queste nuove informazioni.
92 identità Serie A senza ID API univoco restano da chiarire: nessuna associazione inventata.

### Admin e verifiche

Blocco iniziale per campionato/stagione/calciatore, non booleano globale su Player.
Solo SuperUser: modifica, motivazione, revisione attesa, audit e ripristino.
I ricalcoli preservano righe bloccate; il ripristino recupera il valore del modello corrente.
API /api/admin/t90-leagues/{competition}/initial-quotations/... protette server-side.
GET quotazioni non importa dati né chiama provider esterni.

33 test +5subtest passati: scope/ruoli, guest/Basic/Premium/admin/SuperUser/sospesi,
revisioni/lock/ripristino, date/identità dei valori, congelamento annuale, infortuni,
anni solari, trasferimenti e quota. Sintassi Python/JS e migrazione idempotente verificate.
Browser su schema isolato passato: confronto A/B, ordinamenti, dettagli, override e mobile.
Hash dei listini importati e prezzi attuali invariati dopo calcoli e import.
Solo web riavviato in assenza di import attivi, PID171427; HTTP health/app/T90Leagues200,
endpoint ricalcolo iniziale anonimo401.


## Simulazione C: bonus, indisponibilit\u00e0 e ruolo tattico \u2014 7 dicembre

Stato: **solo studio offline, non applicato ai prezzi**. Qt.I simulata nell'app resta la prova B.
Qt. attuale, rose, prezzi di acquisto, formula VT90 e vecchia app statistica non cambiano.
Anche A/B congelati rimangono identici. Le eccezioni possono essere ritoccate dall'utente
con gli override iniziali SuperUser gi\u00e0 disponibili: prezzo, motivazione, revisione, lock e ripristino.
Non trasferire automaticamente la simulazione C sulle quotazioni attive.

La regressione B aveva coefficienti incoerenti, anche negativi per assist e impiego.
C usa vincoli per ruolo: pi\u00f9 bonus attesi non possono abbassare il prezzo a parit\u00e0 degli altri dati.
Segnale offensivo = 3 * gol attesi + assist attesi; i coefficienti di produzione sono non negativi,
con minimo 0.05 crediti per punto bonus atteso per i giocatori di movimento.
Il prezzo intero pu\u00f2 restare uguale per arrotondamento o limite di ruolo.
Non aggiungere nuovamente gol/assist come premio fisso dopo questa valutazione.

### Dati e gerarchia

- Escluse amichevoli, Summer Series, giovanili e coppe anche se metadati generici le etichettano League.
- Un campo mancante in uno spezzone non cancella i valori noti degli altri:
  ogni statistica ha il proprio denominatore di minuti osservati.
- Gerarchia condizionata alla disponibilit\u00e0 osservata: titolare, subentrato, panchina inutilizzata;
  separati infortunato, squalificato e sconosciuto. Le mancate convocazioni non provano una scelta tecnica.
- Minuti NULL con played=false sono zero per la panchina inutilizzata, non un subentro ignoto.
- Partecipazione effettiva prevale su un periodo medico in conflitto.
- Richieste almeno 8 selezioni osservate per stimare l'impiego condizionato;
  altrimenti rimane la proxy aggregata, dichiarata incerta. 339 persone hanno questa evidenza.
- La mancata registrazione prima/dopo un trasferimento resta tra i casi ignoti, senza trasformarsi
  in assenza per scelta tecnica. Non \u00e8 stato ricostruito un calendario completo delle registrazioni.
- Cartellini, squalifiche, nazionale e motivi personali non diventano infortuni.
  Il rischio di assenza al cutoff rimane distinto dalla gerarchia quando disponibile.
- Per gli esteri senza formazioni storiche non si inventano assenze mediche o panchine.

### Seconda stagione e vantaggio tattico

Importata anche la stagione 2024/25, per identit\u00e0 API esatta, solo nelle cache dello studio:
1018 richieste, con lo stesso limite giornaliero globale 7500 e ripresa dalla cache dopo il limite
del primo processo (1000 + 18). 515 identit\u00e0 in cache, 92 non disponibili: niente matching inventato.
Una risposta senza statistiche utilizzabili rimane senza storico, non viene interpretata come zero rendimento.

La memoria storica confronta due regole, senza usare le 13 giornate correnti:
peso 0.6 dei minuti/episodi 2024/25 rispetto al 2025/26, oppure peso adattivo 0.2 quando
ci sono almeno 1800 minuti recenti osservati per quella statistica, 0.6 con campione minore.
Le proiezioni usano 38 gare, minuti attesi condizionati all'impiego e prior di ruolo di 450 minuti.
L'annata pi\u00f9 vecchia non deve schiacciare chi ha migliorato il rendimento recente.

Contesto tattico testato separatamente dal ruolo del listone:
C impiegato da ala/attaccante e D impiegato a centrocampo possono avere vantaggio.
Il profilo annuale congelato indica Puli\u0161i\u0107 Right Winger e Mora Attacking Midfield.
Questo \u00e8 un profilo descrittivo, non una probabilit\u00e0 tattica archiviata per ogni gara.
Evidenza solo da profilo: score 0.6; posizione offensiva osservata per almeno 450 minuti:
quota dei minuti in quel ruolo, se >=50%. Mancante resta ignoto, non equivale a profilo arretrato.
Effetto separato stimato non negativo e limitato a 3 crediti per score=1, oltre la produzione prevista.
Il ruolo P/D/C/A del listone non viene cambiato.

### Risultati sui medesimi 519 ingressi pre-campionato

| Studio | Errore medio | Errore sui 45 iniziali >=15 |
|---|---:|---:|
| A congelato | 2.553 | 5.889 |
| B congelato | 2.703 | 6.622 |
| C1: produzione coerente, mercato, campione bilanciato | 2.723 | 4.111 |
| C2: due anni, memoria fissa | 2.651 | 4.089 |
| C2: memoria adattiva, selezionata dal criterio dichiarato | 2.676 | 3.978 |
| C2: memoria adattiva pi\u00f9 premio tattico separato | 2.688 | 4.089 |

I confronti cambiano sia input sia modello rispetto a B: non isolano l'effetto di un singolo peso.
Il premio tattico separato non migliora questa validazione rispetto al candidato senza premio;
non aggiungerlo automaticamente come maggiorazione fissa. Il criterio offensivo resta gi\u00e0 nel bonus atteso.
A rimane migliore nell'errore complessivo; C riduce soprattutto gli errori sui pi\u00f9 costosi.
Si osserva ancora una sovrastima media di 0.642 crediti: nessuna superiorit\u00e0 generale dichiarata.

| Calciatore | Iniziale importata | B congelato | C2 adattiva |
|---|---:|---:|---:|
| Malen | 34 | 21 | 35 |
| Lautaro | 35 | 24 | 33 |
| Marcus Thuram | 29 | 21 | 26 |
| H\u00f8jlund | 28 | 18 | 24 |
| Puli\u0161i\u0107 | 25 | 21 | 22 |
| Paz | 30 | 29 | 27 |
| Douvikas | 20 | 25 | 21 |
| Kolo Muani | 26 | 1 | 11 |
| Mora, ingresso successivo | 19 | \u2014 | 12 |

Mora \u00e8 una proiezione fuori campione del modello completo: entrato il 24 agosto, non \u00e8 nei 519
n\u00e9 nei MAE. Il suo prezzo 12 non \u00e8 una stima held-out come le prime otto righe.
Kolo Muani e Mora restano sottostimati; H\u00f8jlund/Thuram ancora distanti. Paz \u00e8 peggiore che in B:
non scegliere solo gli esempi favorevoli. Mancano aspettative estive verificate e gerarchie di arrivo.
Non correggere questi nomi con soglie speciali mascherate da algoritmo generale.

Sette famiglie esplorative, cinque gruppi esterni e tre interni per regolarizzazione;
imputazione e scaling sul solo training. Una sola stagione di etichette, nessun holdout indipendente
di campionato/anno e selezione delle idee informata dall'ispezione dei risultati:
i numeri sono diagnostici, non garanzia fuori campione.
Le identit\u00e0 non risolte hanno stime imputate solo per lo studio e non prezzi pubblicabili.
Tutte le righe riportano publishable=false.

Comandi riproducibili:

    .venv/bin/python tools/prepare_t90_initial_history.py --competition serie-a --history-year 2024 --complete-player-year
    .venv/bin/python tools/simulate_t90_initial_c.py
    .venv/bin/python tools/simulate_t90_initial_c.py --extended

Il primo comando riutilizza le risposte gi\u00e0 salvate; gli altri non fanno chiamate esterne n\u00e9 scrivono
prezzi in DB. Confrontano hash di listini importati, quotazioni T90 attuali/iniziali e A/B prima/dopo.
Report dettagliati e CSV in reports/t90-initial-price-trial-c-2026-12-07 e
reports/t90-initial-price-trial-c2-2026-12-07; parametri non attivi in reports/t90-initial-trial-c2-model.json.
Test: test_t90_initial_trial_c.py pi\u00f9 regressioni iniziali/quotazioni/identit\u00e0/quota/auth gi\u00e0 esistenti.

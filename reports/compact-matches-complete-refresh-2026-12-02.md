# Partite compatte, import g3 e aggiornamento completo

Aggiornato: 2026-12-02T17:47:00.003308+01:00. Modifiche attive nel server locale PID 66900.
Asset:20261202-complete-refresh-1. Health, index, match_detail.js e import_center.js HTTP200. Nessuna migrazione pendente.

## Partite duplicate

L'elenco delle partite usava come chiave il testo grezzo della competizione: Serie A e Serie A (Italia) creavano due righe. Ora il confronto normalizza il suffisso italiano e le date, mantiene distinti altri paesi/competizioni, gara inversa e stagione. Le identita API vengono raggruppate solo nello stesso contesto di squadre e competizione. Cambiata la versione del calendario nella cache persistente, compreso l'endpoint preview.

Audit generale:4 gruppi con questo problema nelle stagioni2025-2026/2026-2027: Como-Cagliari21/11/26, Torino-Lazio28/11/26, Inter-Genoa28/11/26 e Cagliari-Frosinone07/11/26. Gli incontri originali restano nel database. Lista HTTP Inter/Genoa e Torino/Lazio verificata: una sola voce per ciascun incontro del28novembre, ID4278 e4293; risultati4-0 e1-2 uguali nelle fonti.

Dettagli in data/runtime/compact-matches-2026-12-02/fixture-alias-audit.json e source-check.json.

## Dettaglio compatto

Nuovo componente match_detail.js collegato a openMatchDetail. Tabelle separate per squadra,8 colonne principali al posto di23: Calciatore, Min, VT90, Voto, G/A, Tiri, Passaggi, Dettagli. Ruolo e impiego sotto il nome; cartellini come indicatori accanto al calciatore. Rimossa la colonna Fonte.

I dettagli individuali apribili mostrano solo metriche disponibili, mantenendo distinti zero e dato assente: attacco, passaggi/precisione, duelli, dribbling, difesa, falli, portiere e rigori. Il backend ora espone anche i campi gia presenti nell'oggetto API che prima non erano collegati al tabellino, come duelli totali/persi, percentuali, dribbling e falli. Nessun recupero remoto nell'apertura della partita.

Se disponibili, statistiche di squadra della partita esatta in un pannello apribile: xG, possesso, tiri, angoli, passaggi, falli, fuorigioco e parate. Mai sostituite con dati stagionali o di un altro incontro. Recuperate anche aprendo la copia Diretta grazie agli ID equivalenti.

Responsive: su mobile le righe diventano schede con etichette; nessuno scorrimento orizzontale a390px o1280px. Conservati ricerca per nome, squadra, ruolo, impiego, ordinamento e link al profilo.

Browser con componente, funzione openMatchDetail e CSS reali, API FastAPI con autenticazione e schema di test isolati, statistiche archiviate reali. Nessun errore JS; verificati toggle da tastiera, ricerca Vasquez,8 colonne, assenza Fonte e gestione null/zero.
Artefatti: detail-desktop.png, detail-mobile.png e browser-check.json nella cartella runtime.

## File g3

astapiazza-2026-2027_formazioni_784052_g3.xlsx falliva per Muric, panchina, con V=4, FV='-' e contributo GS=-4. Il totale e0; l'export usa un trattino invece del numero. Il parser ora accetta FVzero solo se il voto e la somma delle colonne esplicite bonus/malus provano il totale0. Un vero SV, un campo vuoto o contributi incoerenti non vengono trasformati arbitrariamente in zero. Stessa regola per XLSX eCSV e trattini tipografici.

Riconoscimento effettivo: giornata lega3, Serie A7. Upload HTTP201, calcolo batch HTTP200: tutte5 le partite complete senza dubbi usando Hybrid/max3. Evidenza g3-http.json. Non modificato il file originale.

## Aggiornamento completo

Causa dei riepiloghi vecchi: standings aggiornato il1dicembre2026, player_season fermo al23novembre. ApiFootballRecentService saltava player_season, classifiche individuali e team_season.

Il comando di aggiornamento ora esegue anche:
- Tutte le pagine delle statistiche stagionali dei calciatori.
- Classifica squadre e classifiche marcatori, assist, ammonizioni ed espulsioni.
- Riepiloghi statistici di tutte le squadre selezionate.
- Risultati/calendario, dettagli delle gare recenti e statistiche per tempo.
- Rose, trasferimenti, allenatori, infortuni e previsioni delle prossime gare.
- Riconciliazione delle rose Serie A quando vengono trattate tutte20 le squadre della stagione corrente.
- Fonti selezionate della procedura completa, comprese Fantacalcio e probabili formazioni.
- Ricalcolo VT90 esplicito alla fine delle fonti statistiche, con aggiornamento delle cache.

Le richieste mutabili di un aggiornamento non restano su cache con scadenze disallineate. Conservata la cache dei dettagli storici fuori dalla finestra recente. Quote reali e budget configurato restano vincolanti; una fase non riuscita resta parziale o in pausa per quota e non viene dichiarata completa. Una risposta vuota di statistiche stagionali o classifica squadre conserva i dati precedenti e segnala la fase non riuscita.

Nuove configurazioni: tutte5 le fonti selezionate, budget predefinito300, limite massimo esistente500. Programmi e impostazioni precedentemente salvati conservano le scelte esplicite. Un aggiornamento limitato ad alcune fonti continua a rispettare tale selezione.

IMPORTANTE: in questo intervento e stata attivata e verificata la procedura, ma non e stato lanciato un aggiornamento remoto reale. I riepiloghi gia presenti restano al23novembre finche l'utente non avvia il nuovo aggiornamento completo. Non affermare che le classifiche individuali siano gia state ricaricate o che un workflow completo remoto sia concluso. Le verifiche del workflow usano provider simulati e controllano tutte le sezioni, cache, errori, quote e ricalcolo finale.

## Verifiche

127 test e126 subtest superati: calendario/paginazione/cache, importazione completa/recente, accessi admin/basic/premium/anonimi e sessioni sospese, import g3/zeroFV, identita tabellini, sostituzioni VT90, Mantra e modificatori. Compilazione di tutti i sorgenti Python sotto app e node --check dei3 script modificati/nuovi.
Verifiche HTTP e browser con dati reali descritte sopra. Nessun commit, push o deploy esterno, nessuna nuova migrazione. I limiti preesistenti di altre suite restano nel report VT90 precedente.

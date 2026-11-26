# Rose salvate, prestazioni e contrasto — 17 novembre 2026

## Flusso delle rose

- **Crea rosa:** aggiunto «Salva rosa» sotto la rosa generata, con nome lega e squadra. Il salvataggio usa la stagione, il budget e gli ID del risultato effettivamente mostrato e apre la rosa in Valuta rosa.
- **Valuta rosa:** una rosa salvata mostra soltanto i propri calciatori, in ordine portieri, difensori, centrocampisti e attaccanti, poi per nome. Nessun checkbox del listone in questa modalità. Il budget iniziale è di sola lettura; rinomina e cancellazione restano disponibili.
- **Nuova rosa:** listone selezionabile paginato a 40 righe, ricerca e filtro ruolo. Selezioni mantenute fra le pagine, limiti 3/8/8/6 e controllo dei campi prima del salvataggio.
- Caricamenti condivisi fra tab, protezione dai risultati di selezioni precedenti e pulizia dello stato al cambio stagione. I pulsanti mostrano l'operazione in corso e impediscono invii ripetuti durante la richiesta.

## Prestazioni

Il profilo iniziale ha rilevato circa 6,9 milioni di confronti fra nomi di squadre, ripetuti nelle statistiche storiche. Il listone richiedeva **37,7 secondi** e veniva ricalcolato più volte durante la valutazione.

Ora i confronti equivalenti sono riutilizzati durante ciascun calcolo; il listone è conservato negli snapshot locali con versione dei dati e del modello e riusato nella stessa richiesta. Il worker prepara anche il listone dopo gli import. La cache contiene dati calcistici comuni, mai rose private. Cambi ai dati invalidano lo snapshot; resta anche il rinnovo giornaliero.

La ricerca dei cambi combina le frontiere di prezzo/qualità di ciascun ruolo, evitando il prodotto completo di tutte le combinazioni. Il risultato ottimale accessibile a ogni budget è preservato e confrontato con ricerca esaustiva nei test.

Tempi locali misurati: primo listone circa **6,0 s**, successivo HTTP **0,09 s**; creazione **0,58–0,68 s**, valutazione salvata nel browser **0,91 s**, combinazioni **0,29 s**. I tempi dipendono dalla macchina e dai dati.

## Alternative alla creazione

Il modello v4.2 introduce una preferenza casuale limitata a ±3 punti durante la sola ottimizzazione. I punteggi mostrati restano quelli originali; budget, composizione e vincoli dei reparti restano verificati. La valutazione di una rosa e il benchmark sono deterministici. Cinque richieste identiche hanno prodotto quattro rose distinte: con un insieme finito di scelte una proposta può ripetersi.

## Contrasto e verifiche

Corretti sfondi e colori di Crea rosa, Valuta rosa e Previsione calciatore, inclusi KPI, raccomandazioni, punteggi e campi. Controllo visivo Chromium su desktop e mobile.

**255 test e 20 subtest passati**. Controlli browser: generazione, salvataggio, recupero dei 25 giocatori nell'ordine richiesto, valutazione, obiettivi, paginazione; separatamente salvataggio manuale, rinomina e cancellazione della sola rosa temporanea creata per il test. Nessun errore JavaScript rilevato. Verificati HTTP 401 anonimo, 403 Basic e rifiuto dell'accesso a una rosa di altro utente. Tutte le rose temporanee sono state rimosse. Nessuna nuova chiamata ad API-Football.

[Evidenze browser](rosters-browser-qa-2026-11-17.json) · [Evidenze HTTP](rosters-http-qa-2026-11-17.json)

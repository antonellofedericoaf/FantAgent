# Ghedjemis e confronto Forma recente su tre gare

Verifica locale del 17 novembre 2026, Serie A 2026–2027, dati API-Football già importati.

La forma recente di Farès Ghedjemis era già valutabile nella finestra 5: 430 minuti, indice 81,5 e copertura 90%. Il confronto con le cinque gare precedenti non era disponibile. Nel periodo precedente risultano 256 minuti: abbastanza per il minimo 225, ma con dati incompleti sui gol, sui tiri in porta e sui passaggi chiave. La copertura calcolata è 33,15%, appena sotto il minimo 35%. Le due colonne del confronto vengono compilate solo quando entrambi i periodi sono idonei; per questo apparivano entrambe vuote pur essendoci un indice recente.

Passando a tre gare contro tre, i dati dei due periodi sono sufficienti:

| | Ultime tre | Tre precedenti |
| --- | --- | --- |
| Minuti | 250 | 243 |
| Copertura | 92,59% | 62,59% |
| Indice sul riferimento comune | 69,9 | 72,9 |

Variazione: −3 punti, in calo. Il punteggio è relativo ai pari ruolo e alla finestra scelta; il 69,9 su tre gare e l'81,5 su cinque non sono confronti tra gli stessi periodi.

## Modifica applicata

Tre gare contro tre è il nuovo valore predefinito per Forma recente, nel selettore, nell'API senza parametro `window` e nel servizio. Il worker prepara prima questa finestra; cinque e le altre finestre restano selezionabili e preparate. Con meno di sei gare si applica la distribuzione adattiva approvata dall'utente: 2 = 1/1, 3 = 2/1, 4 = 2/2, 5 = 3/2. Rendimento stagionale mantiene la stagione intera e il suo confronto precedente su cinque gare.

La nuova selezione riutilizza gli snapshot della finestra 3 già pronti. Non sono state inventate statistiche mancanti o richieste nuove informazioni al provider. Confronti su tre gare reagiscono più rapidamente, ma risentono maggiormente di singole prestazioni.

## Verifiche

82 test pertinenti passati: finestre adattive da una gara, default a tre, stagione completa, coda/cache, quota e protezione dei piani. HTTP: default identico a `window=3`, finestra 5 ancora disponibile, stagionale conservato. Browser: Premium desktop, Basic e admin mobile, tre gare selezionate inizialmente e confronto Ghedjemis visibile; nessun errore JavaScript o overflow del documento. Compilazione Python, sintassi JS e diff check passati.

Evidenze: [dati e copertura per metrica](ghedjemis-form-window-audit-2026-11-17.json), [HTTP e browser](form-three-qa-2026-11-17.json), [schermata](form-three-premium-2026-11-17.png).

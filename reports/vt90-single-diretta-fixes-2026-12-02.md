# VT90 unico e associazioni Diretta - 2 dicembre 2026

## Risultato attivo

Ogni schermata, grafico, simulazione ed export usa il campo vt90, presentato come VT90. FVT90 rimane il voto con bonus e malus, non una seconda versione del voto base. Rimossa la scelta puro/calibrato. Ricalcolo VT90 indipendente dal caricamento dei voti editoriali Diretta e API-Football. Algoritmo puro invariato, versione vt90_v4.1.

Analisi precedente: 3.716 coppie nella stagione 2026-2027; differenza assoluta media 0,0896, massima 0,9; 3.060 entro 0,1 e 3.604 entro 0,2. Evidenza data/runtime/vt90-single/analysis-before.json.

Le colonne storiche calibrate restano nel database per compatibilita. Le letture correnti le espongono come alias dello stesso VT90, anche quando assente: nessun ripiego sul vecchio calibrato. Le simulazioni condivise gia pubblicate conservano i risultati originali e indicano le impostazioni precedenti. Nessuna riscrittura distruttiva dello storico e nessuna nuova migrazione.

## Ostigard

Nel file astapiazza-2026-2027_formazioni_784052_g7 (1).xlsx l'incontro 0, giornata di lega 7, corrisponde alla giornata Serie A 11. Verifica HTTP reale con schema di test isolato: incontro completo, zero dubbi, Ostigard associato a Leo Ostigard, ID canonico 1219, VT90 6,7. Evidenza data/runtime/vt90-single/ostigard-import-http.json.

Due problemi risolti: le identita provider duplicate vengono ricondotte alle fusioni gia registrate prima di verificarne l'unicita; la normalizzazione di Diretta ora traslittera correttamente i caratteri speciali prima di confrontare i nomi. Gli ID locali 247 e 1826 sono risolti nel catalogo del simulatore, senza introdurre nuove fusioni globali. La scheda del giocatore recupera 13 voti Diretta gia presenti nella stagione 2026-2027.

## Audit Diretta

Controllate 86 righe giocatore-stagione con caratteri speciali nelle stagioni archiviate 2025-2026 e 2026-2027. Recuperati 166 abbinamenti a voti esistenti, per 7 giocatori distinti: Lukasz Skorupski, Leo Skiri Ostigard, Kenan Yildiz, Rasmus Winther Hojlund, Jan Ziolkowski, Albert Gudmundsson, Thorir Johann Helgason. I conteggi comprendono le competizioni archiviate, non soltanto Serie A.

Dettagli con grafia originale in diretta-name-associations-audit-2026-12-02.html e .json. Le categorie di caratteri non attribuiscono una nazionalita. Nessun voto inventato e nessuna modifica dei nomi grezzi. Conservati i vincoli di incontro, squadra, unicita, titolarita e minutaggio. Traslitterazione condivisa estesa a 17 comparatori pertinenti.

## Verifiche e attivazione

- 189 test di regressione e 32 subtest superati: VT90, export, correzioni manuali, import automatico, simulatore, Mantra, modificatori, memoria e identita Diretta.
- Compilazione di tutti i sorgenti Python sotto app e node --check dei 15 script modificati.
- Test frontend grafico, visualizzazione calcio e storico esterno superati (quest'ultimo 12 casi).
- Browser con JavaScript/CSS reali e API FastAPI con autenticazione di test isolata: elenco/dettaglio VT90, un solo voto base, nessun errore JavaScript, nessun allargamento della pagina a 390px. Screenshot vt90-desktop.png e vt90-mobile.png in data/runtime/vt90-single/.
- Cinque scenari browser del simulatore superati, descritti nel report Mantra.
- Nessuna migrazione pendente. Server locale riavviato PID 60438; health e asset HTTP 200; cache asset 20261202-single-vt90-1.

Limiti della verifica: le suite estranee alle modifiche non sono dichiarate interamente verdi. probable_lineup_consensus_reliability_test.py contiene 13 fallimenti; due casi rappresentativi falliscono anche disattivando la nuova traslitterazione, su nomi ASCII. player_summary_test.py contiene un'asserzione storica contro dati vivi (Meret: attese 2 presenze amichevoli, ora 6). Non modificati questi sottosistemi per adattarli ai test.

Nessun commit, push o deploy esterno.

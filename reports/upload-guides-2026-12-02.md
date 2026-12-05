# Guide caricamento immagine ed Excel - 2 dicembre 2026

Aggiunte al simulatore due guide apribili accanto al selettore del file, usando le GIF fornite in ../esempi/guida_xls_jpeg:
- Immagine dall'app: partita, Condividi il match, Lista, Condividi ora e salvataggio immagine; poi Carica e confronta.
- Excel dal sito: Calendario, giornata, partita, Scarica Excel; poi caricamento del file .xlsx.

Gli originali restano invariati. Copiate soltanto le due GIF effettive, senza i flussi Windows Zone.Identifier, in app/web/static/league_guides/guida-immagine.gif e guida-excel.gif; verificata identita' SHA-256.
Le animazioni non vengono caricate o avviate automaticamente. Il pulsante Riproduci guida animata carica la GIF; Ferma animazione e la chiusura del pannello rimuovono la sorgente. Le istruzioni restano leggibili anche senza avviare le GIF. Disponibile apertura in nuova scheda per ingrandire. Layout a due colonne desktop e una colonna mobile.

Verifiche:
- node --check app/web/static/league_simulator.js passato.
- Browser con script e CSS reali e media serviti dal server locale: entrambe le GIF HTTP200 image/gif, nessun download prima della riproduzione, tastiera sui pannelli, play/stop/chiusura corretti, nessun autoplay anche con preferenza di movimento ridotto.
- Nessun errore JavaScript e nessun overflow a 390px.
- Screenshot desktop/mobile e browser-check.json in data/runtime/upload-guide-review/.
- Nessun cambiamento backend, schema o regole del simulatore. Nessun riavvio richiesto: i nuovi file statici sono gia' serviti dal processo locale.
- Asset frontend versione 20261202-upload-guides-1: ricaricare la pagina per vedere le guide.


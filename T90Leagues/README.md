# T90 Leagues

Frontend di prova indipendente su /T90Leagues. Non sostituisce /app.

- Stesso accesso e stesse API delle leghe esistenti per Serie A.
- “Il mio fantacalcio” anche in Serie A: riepilogo reale di squadra, confronto, classifica e VT90 della rosa; punteggi parziali/finali distinti e formazioni avversarie riservate fino alla scadenza.
- Premier League mostra dati reali e VT90 provvisori, oltre al listino sperimentale; la sua demo è disponibile esplicitamente con mode=demo. Liga resta una demo.
- Calcoli demo eseguiti dal motore esistente attraverso un endpoint senza scritture, pubblicazioni o consumo delle simulazioni Basic.
- L'importazione demo legge XLSX/CSV con il parser esistente, senza creare rose o leghe sul server.
- Le modifiche alle leghe reali Serie A sono condivise con "Le mie leghe" dell'app attuale.
- Nessun nuovo processo, database, pacchetto npm o migrazione necessari.

File di questo frontend in assets/; componenti funzionali delle leghe riutilizzati da /static/managed_league_*.js.

Gli ambienti esteri non importano dati reali né assegnano quotazioni ufficiali. Prima dell'attivazione occorrono listini, ruoli, dati e separazione per campionato nel backend delle leghe. La struttura di prova lo indica esplicitamente e blocca richieste alle leghe reali quando è selezionata una demo.

Per rimuovere la prova sono sufficienti il collegamento in app/web/static/index.html, la registrazione del router/mount in app/web/main.py e questa cartella; i componenti e le leghe originali restano utilizzabili.

La cornice del nuovo sito e le demo sono in italiano, inglese e spagnolo. I moduli Serie A riutilizzati mantengono ancora alcuni testi italiani; la traduzione integrale di quei componenti è un passo successivo e non modifica il frontend originale.

La prima versione dei prezzi è descritta in docs/t90-quotation-preview.md. Gestione quotazioni richiede il livello SuperUser; il listino resta di prova e il gioco Premier reale non è ancora attivo.

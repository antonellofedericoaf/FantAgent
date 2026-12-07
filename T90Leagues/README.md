# T90 Leagues

Frontend di prova indipendente su /T90Leagues. Non sostituisce /app.

- Stesso accesso e stesse API delle leghe esistenti per Serie A.
- “Il mio fantacalcio” anche in Serie A: riepilogo reale di squadra, confronto, classifica e VT90 della rosa; punteggi parziali/finali distinti e formazioni avversarie riservate fino alla scadenza.
- Premier League mostra dati reali, VT90 provvisori e listino sperimentale, con leghe Classic reali isolate per campionato; la sua demo è disponibile esplicitamente con mode=demo. Liga resta una demo.
- Calcoli demo eseguiti dal motore esistente attraverso un endpoint senza scritture, pubblicazioni o consumo delle simulazioni Basic.
- L'importazione demo legge XLSX/CSV con il parser esistente, senza creare rose o leghe sul server.
- Le modifiche alle leghe reali Serie A sono condivise con "Le mie leghe" dell'app attuale.
- Nessun nuovo processo o pacchetto npm. Applicare le migrazioni: lo schema PostgreSQL t90_premier_game separa il gioco Premier dalla Serie A.

File di questo frontend in assets/; componenti funzionali delle leghe riutilizzati da /static/managed_league_*.js.

Premier reale riutilizza il motore leghe con API e tabelle separate, account condivisi e soli ruoli Classic.
Il listino è sperimentale e utilizzabile nelle leghe di prova. Il calcolo definitivo resta bloccato finché non è
collegata la pubblicazione ufficiale Premier. Liga resta demo; una demo non scrive nelle leghe reali.

Per nascondere il frontend rimuovere il collegamento in app/web/static/index.html e il mount in app/web/main.py; le leghe originali restano utilizzabili. Conservare i dati Premier creati e le migrazioni già applicate.

La cornice del nuovo sito e le demo sono in italiano, inglese e spagnolo. I moduli Serie A riutilizzati mantengono ancora alcuni testi italiani; la traduzione integrale di quei componenti è un passo successivo e non modifica il frontend originale.

Il modello prezzi 0.2 è descritto in docs/t90-quotation-preview.md; il confronto Serie A è solo in T90Leagues e non altera i listini originali. Gestione quotazioni richiede SuperUser. Le due leghe reali di prova sono descritte in docs/t90-premier-test-leagues.md.

Quotazioni iniziali di prova: Qt.I e Qt. attuale sono separate. In Serie A scegliere Confronto →
Iniziali A / B per le due stime congelate con MAE2.55/2.70 e differenze dai prezzi iniziali importati.
Solo SuperUser può ritoccare/bloccare la Qt.I; il blocco è specifico per campionato e stagione.
Valori economici storici annuali e informazioni di indisponibilità sono spiegati nel dettaglio.
Migrazione075 richiesta. Quotazioni attuali e rose fantasy non vengono modificate.
Dettagli operativi e limiti nella sezione Prototipo iniziale di docs/t90-quotation-preview.md.

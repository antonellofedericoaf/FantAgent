# Import immagini e review panchine - 2 dicembre 2026

## Problemi comuni risolti

- OCR: le due colonne dei nomi ora hanno una lettura separata con fallback alla pagina intera. Vengono rimossi i simboli finali estranei al nome. I badge dei voti mancanti o parziali vengono riletti sulla singola riga.
- Il trattino poco contrastato viene riconosciuto dalla sua forma effettiva nei pixel. Uno spazio vuoto non viene trasformato in senza voto; letture numeriche contraddittorie restano da verificare.
- Nomi abbreviati: supportati prefissi espliciti del nome di 1-3 lettere, come Jo., insieme al cognome completo. Le collisioni restano ambigue e non e' stata abbassata la soglia generale di matching.
- Kevin Carlos: collegati nel solo simulatore i profili Fanta 7547 / Diretta zLSwIsl9 / API 188319, verificati con squadra, ruolo, nome e data di nascita. Nessuna fusione globale dei giocatori.
- I dubbi sui voti delle riserve vengono richiesti se possono effettivamente modificare la formazione secondo le regole selezionate. Un titolare con voto originale incerto resta da verificare.
- La mancanza di VT90 non provoca sostituzioni: i cambi seguono il voto originale e le regole della lega.
- La review distingue il calciatore riconosciuto dal voto da verificare.

## Review richiesta

La sezione privata Panchine e subentri mostra tutte le riserve nell'ordine del file, ruolo, nome associato, voto, fantavoto e impiego. I subentranti sono evidenziati e riportano il titolare sostituito. I titolari originali e sostituiti sono consultabili nei dettagli. Funziona per Excel e immagini, anche a 390px senza tagli o scorrimento laterale della panchina.
I metadati completi della review non vengono inseriti nel link pubblico condiviso.

## Verifica sui file originali

Confronto con astapiazza-2026-2027_formazioni_784052_g9.xlsx, Serie A 2026-2027, giornata 13 (giornata lega 9): tutte le 89 righe dei due screenshot coincidono per nome normalizzato, ruolo, titolare/panchina, voto e fantavoto. Recuperate 45 riserve complessive.

| Immagine | Riserve | Totali originali | Subentri |
| --- | --- | --- | --- |
| WhatsApp Image 2026-12-02 at 10.51.57.jpeg | 21 | 66-77 | Provedel per Martinez Jo.; Cambiaso per Mancini |
| WhatsApp Image 2026-12-02 at 11.00.21.jpeg | 24 | 70-77 | Karlstrom per Samardzic; Ze Pedro per Belghali; Ndour per De Bruyne |

Entrambe le immagini e le corrispondenti partite Excel risultano complete, con zero dubbi nei test. Questo non elimina le richieste di conferma sulle immagini realmente ambigue.

## Validazione

- 73 test e 110 subtest passati: test_league_import_review.py, test_league_import_examples.py, test_league_screenshot.py, test_league_automatic.py, test_league_substitutions.py, test_league_simulator.py.
- py_compile sui moduli backend modificati; node --check sui due script frontend; git diff --check.
- Schema migration: nessuna pendente, nessuna nuova migrazione.
- Upload HTTP reali di entrambe le immagini e dell'Excel, calcolo automatico con catalogo VT90 reale in schema PostgreSQL isolato.
- Verifica visiva desktop e telefono del componente reale, con CSS del repository e risposte HTTP dello schema isolato. Zero errori JavaScript, panchine intere e nessun overflow a 390px. Non e' un test del caricamento autenticato nella sessione privata dell'utente.
- Risposte e screenshot locali in data/runtime/screenshot-2026-12-02/, senza copiare gli originali privati nel repository.

Il server locale e' stato riavviato in sicurezza (PID 42546), health OK. Asset frontend versione 20261202-import-review-2. Ricaricare la pagina e caricare nuovamente gli originali: i vecchi import conservano le precedenti letture e correzioni private.

## Evidenze identita' Kevin Carlos

- https://www.diretta.it/giocatore/kevin-carlos/zLSwIsl9/
- https://www.fantacalcio.it/serie-a/squadre/cagliari/kevin-carlos/7547
- Profilo API locale 188319: Kevin Carlos Omoruyi Benjamin, nascita 2001-04-10. Nessuna affermazione di presenze coincidenti.

## Avatar

Ritentata la generazione built-in in questa sessione: ancora HTTP 429 usage_limit_reached. 179 avatar cartoon-v2 attivi, 2408 foto ancora da trasformare. Ripristino quota indicato dal tool: 2 dicembre 2026 alle 16:36:26 Europe/Rome. Primo mancante Samuel Mbangula, API 346866. Nessun nuovo avatar generato e nessun fallback API a pagamento autorizzato; nessun riavvio automatico schedulato.

# Leghe Premier di prova — 7 dicembre 2026

Sono presenti due leghe reali di test in T90Leagues, con gli stessi 10 utenti.
Il SuperUser può aprirle e amministrarle senza cambiare account.

| Lega | Modalità | Budget | Rose |
|---|---|---:|---|
| TEST Premier · Asta 1000 | Classic, esclusiva | 1000 | 10 da 25 |
| TEST Premier · Listone 250 | Classic, listone | 250 | 10 da 25 |

Ogni rosa contiene 3 portieri, 8 difensori, 8 centrocampisti e 6 attaccanti.
Nell'asta ci sono 250 calciatori distinti: prezzi di acquisto simulati indipendenti dalle quotazioni T90,
spesa per squadra 892..990. Nel listone le dieci rose sono diverse, possono condividere calciatori
e usano i prezzi sperimentali 0.2, spesa 246..250.
Crediti residui e movimenti iniziali sono registrati nel ledger.

Calendario sulle giornate Premier 15..38, formazione iniziale 3-4-3 e 14 riserve per ogni squadra.
Le scadenze di formazione e di mercato restano quelle reali: la creazione delle rose è un caricamento
iniziale amministrativo, non una deroga alle finestre di mercato degli utenti.
Nessun risultato o voto ufficiale è stato inventato; il calcolo finale attende il flusso
di revisione/pubblicazione Premier.

## Collegamenti

- [Asta 1000](http://127.0.0.1:8000/T90Leagues?competition=premier-league&view=rosters&league=-I0O5XFtMC8bGE4VrRjUE8Bl&season_id=pKFunWcHhwlKozKXxOylVuyP)
- [Listone 250](http://127.0.0.1:8000/T90Leagues?competition=premier-league&view=rosters&league=AOFuReiAzYSvln9gUcooAr-e&season_id=XPSnYd--QNaQFYgstno96qca)
- [Confronto prezzi Serie A](http://127.0.0.1:8000/T90Leagues?competition=serie-a&view=quotations)

## Account di test

Gli utenti sono registrati nell'istanza di sviluppo Clerk con email di test verificate,
senza invii di email. Il primo è amministratore di entrambe le leghe; gli altri partecipano.
Sono 10 persone complessive, con un partecipante che svolge anche il ruolo di amministratore.

| Username | Email | Ruolo nelle due leghe |
|---|---|---|
| t90premier01 | t90premier01+clerk_test@example.com | Amministratore e partecipante |
| t90premier02 | t90premier02+clerk_test@example.com | Partecipante |
| t90premier03 | t90premier03+clerk_test@example.com | Partecipante |
| t90premier04 | t90premier04+clerk_test@example.com | Partecipante |
| t90premier05 | t90premier05+clerk_test@example.com | Partecipante |
| t90premier06 | t90premier06+clerk_test@example.com | Partecipante |
| t90premier07 | t90premier07+clerk_test@example.com | Partecipante |
| t90premier08 | t90premier08+clerk_test@example.com | Partecipante |
| t90premier09 | t90premier09+clerk_test@example.com | Partecipante |
| t90premier10 | t90premier10+clerk_test@example.com | Partecipante |

Usare l'accesso tramite codice email dell'istanza Clerk di sviluppo.
Il commissioner ha piano Premium per gestire entrambe; gli altri sono Basic.
Nessuno dei dieci ha privilegi globali di amministratore del sito.

## Riproduzione e audit

tools/seed_premier_test_leagues.py è idempotente: non azzera rose modificate dall'utente.
Richiede istanza Clerk di test; non stampa chiavi o password, né invia comunicazioni.
I risultati locali sono in data/runtime/premier_test_leagues.json e premier_test_leagues_audit.json.
Il report di verifica dei permessi e della UI è reports/premier-game-browser-2026-12-07.json.

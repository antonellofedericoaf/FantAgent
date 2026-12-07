# T90 Leagues: dati Premier e quotazioni sperimentali

## Stato disponibile

Premier League usa i dati reali dell'archivio isolato. Nuove viste: calciatori, calendario/tabellini, classifica,
Quotazioni e Gestione quotazioni. Liga mantiene la demo; la demo Premier resta disponibile esplicitamente con mode=demo.
Il gioco Premier con leghe/mercato reali non è ancora attivo.

VT90 provvisori: stessa funzione calcola_vt90 e stessi pesi del modello vt90_v4.2, alimentata dai dati API-Football.
Non viene pubblicato il rating editoriale del provider come VT90, né la variante calibrata.
SofaScore avanzato e revisione non sono ancora collegati a questo archivio. I voti non sono ufficiali.
Partite non concluse o risposte incomplete non generano voti; cambi di sorgente rendono invisibili i voti precedenti fino al ricalcolo.

## Primo candidato prezzi, non calibrato

Motore t90-price-preview-0.1, esclusivamente per T90Leagues. La prima prova riguarda i 625 calciatori della Premier.
Non legge/scrive quotazioni di produzione, previsioni o algoritmi del sito /app.

| Componente | Prima impostazione di prova |
|---|---|
| Prestazione | FVT90 con le regole standard della piattaforma, ponderato per minuti |
| Bonus | Già compresi nel FVT90: nessun secondo punteggio separato gol/assist |
| Stabilizzazione | 270 minuti iniziali equivalenti a voto 6 |
| Rendimento | 70% stagionale + 30% ultime tre partite della squadra |
| Impiego | 60% quota minuti stagionale + 40% quota nelle ultime tre partite |
| Scala qualità | clamp((FV stabilizzato - 5) / 3, 0, 1) |
| Prezzo | round(1 + (massimo ruolo - 1) * (qualità * sqrt(impiego))^1.5) |
| Massimi ruolo | P25, D30, C40, A60 |
| Budget della lega | Non modifica il listino comune del campionato |

Questi parametri sono un candidato trasparente per le prime verifiche; non sono stati stimati dallo storico.
Lo storico osservato comprende 21 importazioni su 17 date, 607 identità e 12.298 osservazioni.
Le 11.691 transizioni includono importazioni nella stessa giornata e nessuna transizione ha una giornata calcistica certificata:
non vanno presentate come 11.691 aggiornamenti settimanali indipendenti.
La simulazione cronologica e la calibrazione dei prezzi, inclusa la velocità di crescita/calo settimanale,
sono ancora da fare prima di usare i prezzi per acquisti reali.

## Correzioni

Gestione quotazioni è visibile e accessibile solo al SuperUser del sito.
PATCH /api/admin/t90-leagues/premier-league/quotations/{player_id} richiede prezzo intero 1..200
(o null per ripristino), motivazione e revisione attesa. Revisioni obsolete restituiscono 409.
Ogni intervento conserva autore, precedente prezzo effettivo, nuovo prezzo, motivazione e data.
Il ricalcolo mantiene le correzioni manuali; il ripristino riapplica l'ultimo valore del modello.
I test browser modificano esclusivamente copie isolate: nessun prezzo Premier reale è stato corretto manualmente.

## SuperUser e ruoli

Migrazione071 aggiunge is_superuser, vincolato a un solo account e al ruolo interno admin.
L'account proprietario id3 è stato promosso esplicitamente con audit; nessuna promozione tramite email/claim Clerk.
Il ruolo admin interno mantiene compatibili i permessi esistenti. Il SuperUser è riconoscibile nella lista utenti.
Un admin ordinario non può correggere quotazioni T90 né modificare l'account SuperUser.

Proposta dell'utente ancora da completare: SuperUser a livello piattaforma, amministratore e partecipante
a livello della singola lega, piani Basic/Premium indipendenti. La revisione e pubblicazione VT90 nel nuovo
frontend e una gestione esplicita di tutte le leghe vanno ancora collegate. I vecchi endpoint di amministrazione
restano basati sul ruolo admin: non dichiarare completata la separazione complessiva dei tre livelli.

## Verifiche e operatività

- Migrazioni070/071 applicate e idempotenza verificabile col comando ordinario.
- 3.832 VT90 provvisori su 5.600 righe /140partite;625 prezzi di prova.
- 75 test e10subtest passati: import/quote, isolamento, revisioni, anonimo/Basic/Premium/admin/SuperUser/sospesi, Clerk.
- Browser desktop/mobile e regressione SerieA/demo passati; screenshot in reports/screenshots/t90-connected/.
- import_t90_competition.py --ratings-only ricalcola dai dati locali senza chiamate API.
- Un import completato ricalcola i derivati T90 locali; nessuna pubblicazione ufficiale.

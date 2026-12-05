# Riconoscimento automatico giornata import - 2 dicembre 2026

Il caricamento confronta presenze e differenze FV-V con le giornate Serie A archiviate della stagione selezionata. Se emerge una giornata diversa da quella selezionata, la UI attende la scelta fra la giornata proposta e quella corrente prima di avviare il confronto.

## Comportamento

- Il nome del file, la data dello screenshot e la giornata numerica della lega non vengono trattati come giornata Serie A.
- I voti base editoriali non vengono confrontati con i voti statistici VT90. Si usano soltanto presenze esplicite e differenze bonus/malus FV-V, con regole standard.
- Nessun record mancante viene interpretato come assenza. Le presenze brevi possono legittimamente essere senza voto editoriale e non sono contraddizioni automatiche.
- Si escludono dati obsoleti, partite non concluse, identita' ambigue e doppie partite della stessa identita' nello stesso turno.
- Nessuna proposta se una sola giornata ha dati sufficienti, se manca un confronto adeguato con la giornata selezionata, se il campione e' scarso o piu' giornate sono simili.
- Il risultato e' un'indicazione euristica, non una certezza o una probabilita' calibrata. Bonus personalizzati e letture incomplete possono impedire il riconoscimento.
- In caso incerto resta selezionata la giornata iniziale e compare l'invito a verificarla manualmente. Il controllo si ripete cambiando partita; la giornata manuale resta modificabile.

## Implementazione

Nuovo app/services/league_round_detection.py e POST /api/league-simulator/{key}/detect-round.
round_catalogue accetta facoltativamente season_records per riutilizzare la lettura del catalogo della stagione.
L'endpoint usa la proprieta', scadenza, limite di una partita per ospite e accesso alla stagione gia' applicati al simulatore. L'azione e' stata aggiunta alla sola allowlist POST del simulatore, conservando le politiche di accesso della pagina.
La risposta contiene status, suggested_round, selected_round, latest_round, is_previous_round, motivazione ed evidenze aggregate.
Nessuna migrazione o riscrittura di dati statistici.

Soglie: almeno 12 calciatori confrontabili e copertura del 70%; accordo almeno 90%, distacco dal secondo candidato almeno 12 punti, 4 bonus distintivi e 3 coincidenti. Per campioni di almeno 24 giocatori: accordo almeno 85%, distacco almeno 20 punti e 6 bonus coincidenti. Sono soglie conservative di proposta, non percentuali di certezza.

## Verifiche

- Entrambi gli screenshot originali riconosciuti come compatibili con giornata Serie A 13 tramite upload e nuovo endpoint HTTP in schema DB di test isolato: rispettivamente 40/43 e 41/46 giocatori confrontabili. Nessun caricamento privato esistente modificato.
- Test sintetico giornata precedente: proposta giornata 7 mentre e' selezionata 13.
- Test su ambiguita', soli dati di una giornata, dati mancanti nell'ultima, campione insufficiente, bonus personalizzati, voti incerti, brevi presenze, dati obsoleti/non conclusi, doppie partite e vecchi ID verificati.
- Test HTTP su proprieta', ospiti, Basic/Premium/admin, sessioni sospese, pagina chiusa agli ospiti e input non validi.
- Suite complessiva: 104 test e 110 subtest passati. I 18 test dedicati ricontrollati dopo gli ultimi aggiustamenti; controlli Python e node --check passati.
- Browser con controller e CSS reali e API simulate: prima della scelta nessun calcolo; Usa giornata 7 calcola 7; Mantieni giornata 13 calcola 13; casi compatibile e incerto mantengono 13. Zero errori JS e nessun overflow a 390px.
- Prove private locali: data/runtime/screenshot-2026-12-02/round-detection-http.json, round-detection-browser.json e round-warning-{desktop,mobile}.png.
- Server locale riavviato in sicurezza con import inattivi: PID 45815, health OK. Asset versione 20261202-round-detection-1. Ricaricare la pagina e caricare lo screenshot per usare il nuovo controllo.

Gli avatar restano al precedente stato: 179 pronti, 2408 mancanti, quota built-in indicata in ripristino il 2 dicembre alle 16:36:26 Europe/Rome. Nessuna nuova generazione in questo intervento.

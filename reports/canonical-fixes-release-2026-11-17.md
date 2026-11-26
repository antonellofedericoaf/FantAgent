# Identità duplicate, campetto e bonus — 17 novembre 2026

## Calciatori

Ricondotti 81 record duplicati a 60 identità canoniche. I profili API completi confermano i nomi composti; il confronto richiede parole intere e contesto univoco della squadra, non le sole iniziali. Gestiti anche i nomi/cognomi suddivisi diversamente dal fornitore, come Jacobo Ramón / Naveros.

- Ramón: ID canonico 154; vecchi ID 1064 e 1921 mantenuti come alias.
- Kalulu: ID canonico 316; vecchi ID 1224 e 1709 mantenuti come alias.

Statistiche, riferimenti e identità del provider sono stati spostati in transazione; i vecchi collegamenti restano utilizzabili. Anche gli import successivi usano il controllo corretto. Un caso con due candidati Diretta possibili resta da verificare e non viene unito automaticamente.

Backup verificato e protetto: `data/player_identity_backups/players-20261117T195011Z-e1150d2c.jsonl.gz`, con manifest e checksum. [Piano](identity-compound-names-plan-2026-11-17.json) e [risultato](identity-compound-names-result-2026-11-17.json).

## Partita e campetto

Riconosciuti gli alias Ferencvaros / Ferencvarosi TC. La lista del Milan presenta una sola gara del 5 novembre, ID locale 5288, collegato alla partita API-Football 1636208, risultato 0–2. Le righe delle fonti restano conservate; anche il vecchio ID 4720 permette di leggere il dettaglio equivalente.

Il campetto gestisce ora il 4-4-1-1 e altri moduli numerici validi senza richiedere una voce dedicata. Evita duplicazioni delle squadre per alias e usa gli undici API quando completi. In caso di titolari non univoci interrompe la disposizione, evitando assegnazioni arbitrarie e calcoli eccessivi. Basic e Premium non interrogano più l'endpoint dei ruoli tattici riservato all'admin per aprire il campo.

## Gol subiti mancanti

Per Törnqvist il valore API `goals.conceded` era NULL nelle ultime tre partite, pur con minuti e risultato disponibili. Il riepilogo bonus usa il risultato soltanto se il portiere è titolare, ha giocato almeno tutta la durata documentata, non risulta espulso e la sua squadra è identificata. Con minuti parziali, durata mancante o dati incerti il valore resta sconosciuto. Un numero esplicito del fornitore ha priorità.

Risultato verificato: 8 novembre, 1 gol subito; 31 ottobre, 2; 28 ottobre, 4. Le icone appaiono direttamente nelle righe della scheda.

## Verifica

439 test e 30 subtest passati. Verifiche HTTP su riepiloghi, alias, gara unica e contatori; controllo Chromium con Premium, Basic e admin, anche mobile. Il campetto presenta due squadre e 22 titolari per entrambi gli ID della gara. Sintassi JavaScript, compilazione Python e diff check completati. Risultati derivati aggiornati dopo la fusione, senza nuove chiamate al provider.

[Evidenze HTTP/browser](canonical-fixes-qa-2026-11-17.json), [risultati preparati](canonical-fixes-preparation-2026-11-17.json).

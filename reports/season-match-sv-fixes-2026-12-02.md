# Duplicati nei tabellini e sostituzioni S.V. VT90 - 2 dicembre 2026

Aggiornato: 2026-12-02T17:12:36.065406+01:00.

## Risultato attivo

La vista Statistiche / Partite della stagione / Dettaglio partita ricompone le identita delle fonti senza cancellare o fondere globalmente i profili originali. Il catalogo del simulatore usa gli stessi collegamenti supportati da prove ripetute.

Vasquez Johan (Diretta, locale252) e J. Vasquez (API, locale1825 / API35544) sono la stessa identita nel tabellino e nel simulatore. Riscontro:49 partite con partecipazione coerente, una discrepanza di minutaggio registrata nel report. Il nome completo mostrato e Vasquez Johan; il file g4, alla giornata Serie A8, ora riceve VT90 6,2. Gli abbinamenti precedentemente salvati sul252 vengono risolti sul1825. Non introdotta una fusione globale dei giocatori.

## Controllo completo dei nomi

Analizzate 43234 presenze Diretta/API archiviate, raggruppate in 1532 gruppi partita/squadra. Ricostruzione prima/dopo della deduplicazione delle presenze: 22886 contro 22553 righe; 333 righe duplicate rimosse dalla vista ricostruita, in 288 gruppi. Questo conteggio non comprende i duplicati aggiunti soltanto dalle formazioni, corretti separatamente.

Verificati24 collegamenti di identita con riscontro ripetuto. Nomi abbreviati e caratteri nordici, baltici e altri diacritici vengono confrontati usando la traslitterazione condivisa, conservando la grafia delle fonti. Gestite anche le iniziali come Þ., che diventano due lettere durante la traslitterazione.

Criteri: stessa partita, stessa squadra, nomi compatibili, identita univoche in entrambi i sensi. Per il collegamento tra giornate servono almeno3 partite con due minutaggi informativi distinti, oppure almeno6 partite coerenti. Discrepanze isolate sono documentate e ammesse solo con almeno6 partite coerenti e almeno90% di accordo; non si riscrivono i minutaggi. L'ambiguita dei nomi viene valutata prima dei minuti, per impedire che minutaggi casualmente uguali distinguano omonimi.

Quando le prove ripetute non bastano, il singolo tabellino puo unire due righe solo con identita reciprocamente univoche, titolarita documentata e differenza di minutaggio non superiore a1. Le formazioni non possono aggiungere una riga separata per un ID gia presente: corretti anche i casi Sow/Paz. Nessuna risoluzione arbitraria se i nomi corrispondono a piu giocatori.

Elenco completo con nomi originali, prove e casi non collegati globalmente:
- season-match-players-audit-2026-12-02.html
- season-match-players-audit-2026-12-02.json

Controllati anche 48 dettagli reali del servizio, comprendendo tutte le22 partite Genoa 2026-2027 presenti nella lista e incontri rappresentativi per ogni identita analizzata: nessun ID duplicato nella stessa squadra, al massimo una riga per Johan Vasquez del Genoa.

## Sostituzioni: tutti gli S.V. confermati

Il calcolo ora ricostruisce due formazioni indipendenti:
- Originale: presenze, voti e fantavoti del file, per mantenere fedeli totale e risultato.
- VT90: gli S.V. accertati vengono sostituiti secondo ordine panchina, ruoli, cambio modulo, limite cambi e riserve d'ufficio configurati.

La regola non dipende soltanto dai15 minuti: comprende le assenze accertate e gli altri stati S.V. confermati. I dati mancanti di ruolo/minuti/statistiche e le partite provvisorie restano distinti da un S.V.; non scatta un cambio per aggirare un'identita non associata o statistiche da aggiornare. Un voto VT90 esistente resta valido anche sotto15 minuti, se il modello lo ha assegnato per eventi decisivi.

Le riserve S.V. vengono saltate. Se non c'e un subentro consentito, la squadra gioca con meno calciatori senza richieste inutili. Restano da verificare i problemi reali nei dati necessari al confronto. Modificatori e capitano/vice seguono ciascuna formazione separatamente. In Mantra si ricalcolano adattamenti e malus della nuova formazione, senza applicare due volte il malus gia incluso nel fantavoto originale.

Review aggiornata: formazione effettiva VT90, originale separato, stato della panchina con colonne V/FV/VT90, entrante/uscente e posti scoperti. Card generata dalla formazione effettivamente usata.

## File g4

File: astapiazza-2026-2027_formazioni_784052_g4.xlsx.
Giornata della lega4, giornata Serie A8 riconoscibile dal controllo automatico.
Le5 partite via HTTP risultano complete, zero dubbi, con Cambio modulo Hybrid e massimo3 sostituzioni. Hybrid serve per ricostruire l'ultima partita: i titolari sono3-5-2, il file dichiara3-4-3 e il totale originale richiede un cambio di ruolo. La scelta non e stata cambiata automaticamente per tutte le leghe.

Esempi con Hybrid: Dimarco esce per Miranda J.; Samardzic per Njie; Scamacca per Zaniolo; Mora per Monterisi. Lobotka e Sucic P. vengono saltati quando sono riserve S.V. Originali conservati:72,5-76;68,5-68,5;66,5-70,5;78-73,5;79-85.

Evidenze: data/runtime/season-match-audit-2026-12-02/g4-http.json, browser-check.json, detail-check.json, sv-review-desktop.png, sv-review-mobile.png, sv-card.png.

## Verifiche e attivazione

202 test e47 subtest superati: nomi/omonimi/diacritici, tabellini, tutti gli stati S.V., assenze, dati insufficienti, panchina e limiti, Classic/Mantra, modificatori, capitano, memoria import, riconoscimento giornata e VT90.
Compilazione di tutti i sorgenti Python sotto app e node --check dei due script aggiornati.
Browser con controller/CSS reali e API FastAPI con autenticazione/database di test isolati, dati reali del file e calendario/OCR non coinvolti: fixture0/3/4, nessun errore JS, nessun overflow a390px. Il riconoscimento giornata e controllato nella prova browser per evitare il dialogo di conferma; la rilevazione reale della giornata8 e verificata separatamente.
Test HTTP delle5 partite, precedente associazione252 e generazione PNG privato superati.

Server locale attivo PID 64289; health e asset HTTP200; cache frontend20261202-sv-lineups-2. L'endpoint live dei tabellini richiede autenticazione (401 nel controllo anonimo); verifiche dati e browser eseguite attraverso il servizio reale e autenticazione di test isolata, senza aggirare l'accesso dell'applicazione.
Nessuna nuova migrazione, nessun commit/push/deploy esterno. Le limitazioni preesistenti delle altre suite restano descritte nel report VT90 precedente.

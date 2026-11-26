> Aggiornamento 17 novembre 2026: [audit attuale di Analisi e nuove proposte](reports/analysis-review-2026-11-17.md), [metriche e Forma v5](reports/basic-metrics-lineups-release-2026-11-17.md). Le sezioni precedenti restano come storico.

# Revisione algoritmi e prossimi passi

## Correzioni duplicate e bonus — 17 novembre 2026

Risolti casi segnalati in Statistiche: Ramon canonico 154 (alias 1064/1921),
Kalulu canonico 316 (alias 1224/1709). Riconosciuti nomi composti e suddivisioni
API differenti di nome/cognome con parole intere e contesto squadra univoco.
81 record uniti in 60 identita verificate, con backup e alias dei vecchi ID.
Anche ApiFootballImportService usa il controllo corretto per gli import futuri.
Caso ambiguo Doucoure con due identita Diretta ancora escluso dall'unione.
Backup: data/player_identity_backups/players-20261117T195011Z-e1150d2c.jsonl.gz.

Alias Ferencvaros / Ferencvarosi TC riconosciuti: una sola Milan-Ferencvaros
5 novembre, ID locale 5288/API 1636208. Vecchio match 4720 consultabile come
equivalente. Campetto: supporto 4-4-1-1/moduli numerici validi, due squadre e
22 titolari, priorita agli undici API, niente chiamate admin per Basic/Premium.

Tornqvist: campo API goals.conceded nullo nelle ultime tre gare; icone ora 1/2/4
mediante risultato e durata documentata, soltanto per portiere titolare presente
per tutta la gara e senza espulsione. Durata, squadra o minuti incerti non vengono
indovinati. Recupero applicato ai bonus della scheda, non ai dati grezzi archiviati.

439 test e 30 subtest passati; verificati riepiloghi, alias, partita unica,
campetto e icone in Chromium Premium/Basic/admin e mobile. Nessun errore JS.
[Rapporto e prove](reports/canonical-fixes-release-2026-11-17.md).


## Consegna: coppe/amichevoli, scheda e selettori — 17 novembre 2026

Utente ha scelto tutte le competizioni, incluse amichevoli, per Forma recente.
Default 3/3, filtri Tutte / Ufficiali / Serie A; stagionale ancora Serie A.
Gare senza statistiche individuali escluse dal calcolo, mantenute nel calendario.
Coppe con minuti e rating importate; per tutte le 104 amichevoli concluse e tre
Como Cup il provider non ha restituito questi valori: nessun indice inventato.

Import 2026–2027 terminato: aggiunte 192 gare di calendario, 155 concluse.
Di queste, 48 hanno minuti e rating (19 Coppa Italia, 16 Champions,
8 Europa League, 5 Conference); 107 hanno copertura parziale. Dati e avversarie
conservati, ID canonici mantenuti. Quota indicata a fine fase finale: 243.
`import_api_football_full.py --all-competitions` completa un import Serie A con
le gare extra; Aggiorna tutto esegue entrambi i passaggi, con cache incrementale.
Interruzioni marcate correttamente; limitato l'arricchimento dei nuovi profili
avversari per dare priorita alle statistiche senza consumare la quota in foto.

Scheda: ripristinati Impiego e assenze e calendario delle gare saltate, con
motivi supportati dai dati, trasferimenti e rientri, ignoti separati dalle
assenze confermate. Aggiunte icone/quantita nella riga per gol, assist, rigori,
rigori parati, autogol e gol subiti del portiere; titolare/subentrato esplicito.
Grafica della scheda mantenuta. Le righe legacy non duplicano il calendario API.

Tutti i selettori di club limitati alle partecipanti Serie A della stagione
selezionata: `/api/teams` restituisce 20 squadre con flag is_serie_a. Team.league
storico non e usato come prova di appartenenza. Avversarie non cancellate.
Cache modello v4, 30 varianti principali pronte; coda/import attivi a zero.
436 test e 30 subtest passati; verificati HTTP e browser Basic/Premium/admin/mobile.
Rapporto: [consegna completa](reports/all-competitions-release-2026-11-17.md).


## Forma recente: default tre gare contro tre — 17 novembre 2026

Impostato 3 contro 3 come default nel frontend, API senza window e servizio.
Il worker prepara prima la finestra 3; le altre restano disponibili. Con meno di
sei gare si conserva il confronto adattivo approvato. Lo stagionale mantiene
la stagione completa e il confronto 5/5. Soglie e formule per finestra esplicita
non cambiano: gli snapshot 3 gia pronti sono riutilizzabili.

Ghedjemis: a 5/5 il periodo recente era idoneo (430 min, indice 81,5), ma quello
precedente aveva copertura 33,15% sotto 35%, con indicatori incompleti. A 3/3:
250 contro 243 minuti, indici 69,9 contro 72,9, delta -3. Dettagli in
[rapporto Ghedjemis](reports/ghedjemis-form-window-audit-2026-11-17.md).
82 test pertinenti passati; HTTP e browser Basic/Premium/admin verificati.
Nessuna nuova richiesta API-Football. Server locale aggiornato.


## Forma v3 e preparazione risultati — implementate il 17 novembre 2026

Approvazione utente ricevuta e correzioni applicate. Stato verificato e formule:
[rapporto di consegna](reports/form-v3-release-2026-11-17.md).
L'[audit precedente](reports/player-form-audit-2026-11-17.md) documenta i difetti prima della correzione.

Confronto adattivo sulle gare squadra: 2 = 1 contro 1; 3 = ultime 2 contro prima 1;
5 = 3 contro 2; 9 = 5 contro 4; almeno 10 = 5 contro 5. La gara in piu appartiene
al periodo recente. Con una sola gara si mostra il rendimento ma non una variazione.
Valori per 90 minuti, rating pesato per minuti, campione iniziale esplicito,
minimi di minuti/copertura e riferimento comune per il delta. Pesi portieri
40% rating, 35% percentuale parate, 15% porte inviolate, 10% gol subiti /90.
Pesi e soglie euristici, non calibrati. Passaggi completati ignoti restano mancanti.

Distinte Forma recente, Rendimento stagionale, disponibilita e impiego.
Normalizzate Serie A / Serie A (Italia). Saelemaekers: 0 minuti nelle ultime 5,
indisponibilita segnalata, indice recente non valutabile. Samardzic: 102 minuti,
pochi minuti rispetto al minimo 225, indice recente non valutabile.

Migrazioni 042–043 applicate. Coda persistente, letture senza calcolo delle viste
Forma/Analisi/Affari; l'ultima versione completa resta visibile durante aggiornamento.
Worker dopo quiete degli input e fine import bulk della stagione; pubblicazione atomica.
Forma e Affari non scadono solo per cambio giorno; scadenze temporali per disponibilita,
Analisi anche giornaliera. Risultati preparati per 6 finestre e tutte le 20 squadre:
28 varianti standard, piu finestra 4 verificata a freddo; coda finale vuota.

L'Analisi riutilizza i riepiloghi squadra anziche aprire schede complete duplicate:
Inter evita 14 richieste; pagina completa circa 1,5–1,7 s nel browser locale.
Il backend dell'analisi preparata risponde in circa 21–22 ms. Nessuna prova di carico.
403 test e 30 subtest passati; verificati Basic/Premium/admin e mobile, senza errori JS.
Basic resta limitato a 7 identita anche con filtri/ricerca; richieste anonime 401.
Nessuna chiamata API-Football aggiuntiva per questa consegna.

Percorso attivo: `FormSnapshotService.build`; `PlayerFormService.rank` resta per
compatibilita dei vecchi servizi/test. CLI locale: `prepare_derived_results.py --season 2026-2027`.
Non attivati nuovi cron, deploy o ulteriori import. Server locale aggiornato disponibile.

17 novembre 2026. Le correzioni A/B/C/D sono state approvate e implementate.
Le sezioni di diagnosi e proposta riportano la revisione iniziale del 16 novembre;
lo stato corrente e i limiti verificati sono in WORK_STATUS.md. I modelli appresi
e la loro calibrazione restano subordinati a dati e backtest validi.

## Ottimizzazioni implementate

Snapshot PostgreSQL per Analisi, riepilogo Serie A, statistiche avanzate e Forma.
La migrazione 036 invalida i risultati quando cambiano le tabelle sportive, anche
tramite CLI o altri worker. Per Forma, Analisi e Affari le migrazioni 042–043 aggiungono
preparazione in background e scadenze temporali: la richiesta legge l'ultima versione
completa o attende il risultato messo in coda, senza eseguire il calcolo nel percorso web.
Le statistiche ordinarie mantengono la propria cache e paginazione.

Paginazione server da 40 righe, selezione 30/40, filtri e ordinamenti globali prima
del taglio. La revisione iniziale lasciava pesi e formule invariati; le successive
correzioni approvate sono ora attive, con una nuova versione della cache.
Probabili: cache segnalata come vecchia dopo sei ore; ultimo risultato valido conservato
se il refresh fallisce. GET ordinaria non scarica fonti; refresh riservato agli admin.

## A. Analisi e undici probabile

Nel campione Inter memorizzato: dieci 3-5-2, un 3-1-4-2, zero 4-3-3. Lo storico
sceglie 3-5-2, ma TeamAnalysisService confronta altri moduli privilegiando la somma
delle probabilità individuali senza priorità storica. L'ultima formazione osservata è
del 19 settembre: accordo nello storico non significa certezza attuale.

Nelle osservazioni di Lavelli entrano Inter U20/U23 e Italia U20. Nel campione senior
ispezionato ha zero partenze da titolare e cinque minuti nelle ultime cinque gare.
La presenza giovanile può attivare il fallback recente; non è stato riprodotto con
certezza l'esatto undici visualizzato dall'utente.

Proposta: separare prima squadra, giovanili e nazionali; filtrare stagione, competizione
e data-obiettivo. Dare precedenza al modulo recente osservato e penalizzare ruoli
adattati; esplorare alternative motivate da assenze o evidenza tattica. Niente fallback
basato su una sola presenza fuori squadra. Mostrare copertura, data e motivo della scelta.
Poi confrontare regressione logistica regolarizzata e gradient boosting su titolarità,
minuti, disponibilità e calendario. La scelta dipende da un backtest, non dal nome del
modello: prevedere le scelte dell'allenatore differisce dall'ottimizzare la squadra.

## B. Forma calciatori

Il peso rating cerca rating ma le metriche producono average_rating: il voto diventa
un contributo costante. La titolarità è calcolata sulle presenze individuali, non su
tutte le partite squadra. Mancanti trattati da valore neutro e confidenza fissa al
100% possono dare indicazioni troppo rassicuranti.

Proposta: correggere il voto; finestre sulle gare reali della squadra; distinguere
mancante da zero. Confronti per ruolo, metriche per 90 con campione minimo,
attenuazione dei valori su pochi minuti verso la media di ruolo, decadimento recente
e confidenza basata sulla copertura. Separare forma, probabilità di giocare e bonus attesi.

## C. Affari e plusvalenze

Proposta: allineare identità, squadra senior, stato ACTIVE e precedenza delle fonti.
Costruire transizioni tra import consecutivi della stessa stagione, conservando
giornata e acquisizione. Import ripetuti nello stesso turno non sono nuove giornate;
i buchi nello storico devono essere visibili. Separare variazione QA e utilità fantacalcio.

Valutare QA precedente, andamento, variazione voto/fantamedia tra import, minuti,
titolarità, ruolo, prezzo e disponibilità. Confronto con baseline QA invariata e
validazione cronologica. Se lo storico è scarso, usare un punteggio euristico dichiarato,
non percentuali apparentemente precise. Rialzo/stabilità/ribasso devono sommare 100%.

## D. Probabili formazioni

Proposta: calendario locale come base delle partite invece di una sola testata;
segnali associati alla stessa squadra/partita; distinzione tra percentuale pubblicata
e valore interno. Pesi delle fonti basati su freschezza e accuratezza verificata,
senza duplicare articoli copiati; mostrare disaccordi e formazione ufficiale quando disponibile.
La revisione implementata usa calendario locale, freschezza, deduplicazione e
copertura esplicita; nessuna accuratezza storica delle fonti viene inventata.

## Verifica e ordine dei prossimi passi

1. Correzioni A/B/C/D implementate e verificate con test offline.
2. Configurare e provare il provider autorizzato, controllando copertura della stagione.
3. Backtest per giornata senza dati futuri: titolari corretti su 11, Brier score,
   calibrazione, errore variazione QA e confronto col modello precedente.
4. Precalcolo dopo import implementato; monitoraggio e prove di carico restano da fare.
5. Produzione: email su dominio pubblico, pagamenti, backup con ripristino,
   HTTPS e collaudo dei piani utente.

## Riferimenti

- [Selezione ottima, obiettivo distinto dalla previsione](https://arxiv.org/abs/2303.12385)
- [Calibrazione e Brier score](https://scikit-learn.org/stable/modules/calibration.html)
- [StatsBomb, metriche per 90 e contesto](https://blogarchive.statsbomb.com/articles/soccer/understanding-statsbomb-radars/)
- [API-Football, copertura per stagione e partita](https://www.api-football.com/documentation_v3)
- [API-Football, piani e limiti](https://www.api-football.com/pricing)
- [Sportmonks, probabili editoriali premium](https://docs.sportmonks.com/v3/endpoints-and-entities/endpoints/premium-expected-lineups)
- [StatsBomb Open Data, selezione di dataset](https://github.com/hudl/open-data)

## Stato delle fonti dati

Le richieste anonime SofaScore verificate rispondono HTTP 403; il vecchio checkpoint
riportava venti squadre fallite. Questo non prova un blocco permanente. Il checkout
contiene una migrazione a API-Football: API_FOOTBALL_KEY e ora configurata sul server: Serie A 2026–2027 e 2025–2026
importate e verificate. Vedere WORK_STATUS.md per dati, quota e risultati attuali.
La copertura delle statistiche cambia per stagione/partita e il piano gratuito limita
richieste e stagioni: verificare prima la Serie A richiesta nella documentazione ufficiale.
La successiva richiesta dell’utente sostituisce la conservazione in lettura: le
statistiche SofaScore sono escluse dai lettori attivi. Backup verificato creato; dopo il recupero delle due stagioni le statistiche
SofaScore sono state rimosse dal DB operativo. Le differenze storiche restano
documentate nel backup e nel report di migrazione.

Misure storiche prima della revisione API-only (non rappresentano lo stato attuale):
41 test passati, inclusi test specifici di compatibilità delle fonti. Browser: riepilogo 40 righe, pagina 2 da 8 righe,
selezione 30 righe, ordinamento multiplo e tre sessioni verificate. Tempi locali a
cache valida: analisi Inter circa 0,02-0,03 s (primo calcolo circa 22 s), riepilogo
Serie A circa 0,02 s, Forma Serie A circa 0,04 s. Non sono misure di carico in produzione.

Nel precedente campione con storico SofaScore, Forma consolidata restituiva 10 calciatori:
primo calcolo locale 1,18 s, lettura salvata 0,01 s. Aggregati avanzati: 31 risultati,
primo calcolo 0,68 s, lettura salvata 0,012 s. Questi campioni riflettono i dati e i
filtri disponibili nel database locale, non una copertura completa garantita.


## Pesi Forma v5 — 17 novembre 2026

Pesi nominali delle metriche osservate; vengono mantenuti i controlli di copertura e minuti. Le metriche disponibili vengono normalizzate come previsto dallo score per ruolo, senza imputare valori zero ai dati mancanti.

| Ruolo | Metriche e pesi |
| --- | --- |
| Portiere | Rating 40%, parate percentuali 35%, clean sheet 15%, gol subiti/90 10% |
| Difensore | Rating 25%, contrasti/90 18%, intercetti/90 18%, duelli vinti % 14%, contributi gol/90 10%, passaggi chiave/90 10%, falli commessi/90 5% |
| Centrocampista | Rating 25%, passaggi chiave/90 18%, precisione passaggi 10%, azioni difensive/90 10%, assist/90 10%, gol/90 10%, dribbling riusciti/90 8%, duelli vinti % 5%, falli subiti/90 4% |
| Attaccante | Rating 25%, gol/90 25%, assist/90 15%, tiri in porta/90 15%, passaggi chiave/90 8%, dribbling riusciti/90 8%, falli subiti/90 4% |

Per gol subiti e falli commessi, meno è meglio. Le percentuali dei duelli e delle parate usano soltanto osservazioni con numeratore e denominatore disponibili nella stessa gara. Non si ricavano passaggi completati da un campo la cui unità è ambigua. Sono pesi euristici, ancora da validare con un backtest temporale.

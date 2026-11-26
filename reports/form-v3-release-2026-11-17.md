# Forma v3 e risultati preparati — 17 novembre 2026

Implementate le correzioni approvate, inclusa la scelta dell'utente sul confronto con poche gare. Applicazione locale: http://127.0.0.1:8000/app. Backend FantAgent, marchio Tattica 90. Nessuna pubblicazione in produzione.

## Finestre adattive

Si contano le gare effettive della squadra in Serie A, non le sole presenze del calciatore. Le etichette `Serie A` e `Serie A (Italia)` sono ora riconosciute entrambe. Le gare future e le altre competizioni sono escluse.

| Gare disponibili | Periodo recente | Periodo precedente |
| --- | --- | --- |
| 1 | 1 | nessuno: variazione non disponibile |
| 2 | ultima 1 | prima 1 |
| 3 | ultime 2 | prima 1 |
| 4 | ultime 2 | prime 2 |
| 5 | ultime 3 | prime 2 |
| 6 | ultime 3 | prime 3 |
| 7 | ultime 4 | prime 3 |
| 8 | ultime 4 | prime 4 |
| 9 | ultime 5 | prime 4 |
| almeno 10 | ultime 5 | 5 immediatamente precedenti |

Per una finestra selezionata N diversa da 5 si applica la stessa regola fino a 2N gare. Con un numero dispari la gara aggiuntiva appartiene al periodo recente. I periodi sono disgiunti; medie e statistiche per 90 minuti rendono confrontabili durate diverse. Meno di 2N gare comporta l'etichetta di campione iniziale.

## Indice, campione e andamento

La vista separa Forma recente e Rendimento stagionale. L'indice 0–100 è relativo ai pari ruolo e non rappresenta probabilità di titolarità, bonus o recupero fisico. Il rating API è una valutazione della prestazione, mediata pesando i minuti; il suo peso percentuale nell'algoritmo è un'altra cosa.

Per pubblicare un indice recente servono almeno 45 minuti per gara del periodo: 45 su una gara, 90 su due, 225 su cinque. Per lo stagionale il minimo è `min(225, 45 × gare)`. Le assenze non diventano prestazioni zero. I calciatori con pochi minuti restano consultabili con statistiche osservate e indice non valutabile.

Occorrono indicatori disponibili per almeno il 60% dei pesi e copertura almeno `35% × min(1, gare_del_periodo / 5)`. La copertura considera, per ogni metrica, peso, minuti osservati rispetto ai minuti squadra e supporto fino a 225 minuti. Si tratta di soglie euristiche, non di accuratezza misurata.

Per ogni metrica si calcola un percentile tra pari ruolo, con pari merito trattati allo stesso modo. Le statistiche per 90 minuti sono attenuate verso la media del ruolo con 225 minuti di supporto iniziale: `(valore × minuti + media_ruolo × 225) / (minuti + 225)`. I pesi delle metriche mancanti sono esclusi e quelli disponibili rinormalizzati; un valore assente non equivale a zero.

La variazione confronta due punteggi sullo stesso riferimento e sulle metriche comuni. Il supporto delle metriche è pareggiato al minimo dei due periodi: due contro una gara con identiche prestazioni per 90 minuti non produce una crescita artificiale. Il delta è recente meno precedente; tra -2 e +2 punti esclusi l'etichetta è stabile. Se un periodo non ha dati sufficienti, il confronto resta non valutabile.

| Ruolo | Pesi normalizzati prima di eventuali dati mancanti |
| --- | --- |
| Portieri | rating 40%; percentuale parate 35%; porte inviolate 15%; gol subiti /90 10% |
| Difensori | rating 27,78%; contrasti 22,22%; intercetti 22,22%; duelli vinti 16,67%; gol e assist 11,11% |
| Centrocampisti | rating 27,78%; passaggi chiave 22,22%; precisione passaggi 16,67%; azioni difensive 11,11%; assist 11,11%; gol 11,11% |
| Attaccanti | rating 27,78%; gol 27,78%; assist 16,67%; tiri in porta 16,67%; passaggi chiave 11,11% |

Per i portieri la percentuale di parate usa parate/(parate + gol subiti) con dati noti. Zero tiri affrontati lascia il rapporto non definito. Le porte inviolate richiedono almeno 60 minuti; meno gol subiti /90 è meglio. Il volume di parate resta visibile senza essere premiato direttamente.

## Disponibilità e casi verificati

La disponibilità usa episodi datati, eventi espliciti, segnalazioni API per gara e ultima presenza effettiva. Un generico `injured=false` del profilo non annulla da solo un episodio corroborato; le fonti discordanti sono indicate. `Questionable` resta da verificare. Le segnalazioni per gara hanno una finestra euristica di 21 giorni; un episodio remoto non corroborato viene segnalato da verificare. Una presenza successiva supera l'episodio precedente. Nessuna segnalazione non garantisce la disponibilità.

| Caso, finestra 5 | Minuti recenti | Risultato attuale |
| --- | --- | --- |
| Saelemaekers Alexis | 0 | indisponibilità segnalata; indice recente non valutabile; evidenze consultabili |
| Samardzic Lazar | 102 | pochi minuti rispetto al minimo 225; indice recente non valutabile; statistiche osservate visibili |

Il rendimento stagionale può restare consultabile anche per un calciatore indisponibile oggi: misura prestazioni passate. Non è presentato come forma attuale. Sono disponibili filtri per ruolo, nome, andamento, indice valutabile, poco impiego e indisponibilità; la paginazione resta sul server.

## Preparazione e lettura

Migrazioni 042 e 043 applicate: coda persistente delle richieste e scadenza temporale degli snapshot. I percorsi Forma, Analisi e Affari leggono risultati condivisi già preparati. Su una variante assente rispondono 202 e richiedono preparazione in background; l'interfaccia attende e rilegge. Durante un aggiornamento viene servita l'ultima versione completa con indicazione esplicita. Le letture non attendono il lock del calcolo.

Il worker osserva le revisioni degli input, attende 60 secondi di quiete e controlla che gli import API bulk della stagione siano terminati. Un lock PostgreSQL impedisce preparazioni concorrenti tra processi. La pubblicazione è atomica e subordinata a input ancora validi. Le varianti storiche richieste controllano anche l'import della propria stagione.

Forma e Affari non scadono per il solo cambio di giorno: cambiano con i dati pertinenti. Le evidenze di disponibilità hanno anche una scadenza temporale. Analisi mantiene la validità giornaliera per i suoi elementi legati alla data. Le sole importazioni Fantacalcio di quote/voti non invalidano Forma recente o Analisi. L'aggiornamento avviene dopo modifiche dei dati, quindi anche dopo un import settimanale; questi cambiamenti non installano una nuova pianificazione degli import.

Preparati 28 risultati standard: sei finestre recenti (3/5/8/10/15/30), rendimento stagionale, Affari e analisi delle 20 squadre effettive del calendario. Verificata anche la variante 4 richiesta a freddo: inventario finale 29 snapshot, coda vuota. Ripreparazione manuale, sempre con soli dati locali:

```bash
.venv/bin/python prepare_derived_results.py --season 2026-2027 --report reports/preparation.json
```

Basic mantiene al massimo 7 identità canoniche anche cambiando ruolo, ricerca o ordinamento. L'analisi conserva la quota giornaliera e rimborsa la richiesta quando il risultato è ancora in preparazione. Le viste condivise non memorizzano dati di account o autorizzazioni nella cache sportiva.

## Verifiche e limiti

Suite pertinente: **403 test e 30 subtest superati**. Inclusi casi da 1 a 11 gare, confronti dispari senza crescita artificiale, indisponibilità, copertura/minuti, portieri, lettura durante calcolo, coda e limiti dei piani. Compilazione Python, controlli sintattici JavaScript e `git diff --check` superati.

Browser Chromium: Basic e Premium desktop, admin mobile 390px, filtri, pesi, ricerca dei due casi, cambio vista e finestra, senza errori JavaScript né overflow dell'intero documento. Le tabelle ampie scorrono internamente. Richieste anonime rifiutate con 401. Anche Affari e la previsione del singolo calciatore rispondono 200 utilizzando il risultato canonico preparato ([evidenza HTTP](form-v3-deals-http-2026-11-17.json)).

Misure locali, non prove di carico: Forma recente circa 65–147 ms nelle richieste registrate; Analisi Inter già preparata circa 21–22 ms, con la stessa data di creazione su letture ripetute. Una variante non preparata è passata da 202 a pronta in circa 10,2 secondi senza calcolo nella richiesta web. La pagina Analisi riutilizza inoltre i riepiloghi squadra già ricevuti: per Inter evita 14 richieste alle schede complete. La pagina completa e risultata pronta in 1,665 e 1,500 secondi in Chromium, senza errori JavaScript ([evidenza](form-v3-analysis-browser-2026-11-17.json)).

Nessuna nuova richiesta al provider API-Football è necessaria o è stata avviata per questa preparazione. Restano limiti dichiarati: pesi e soglie non sono calibrati mediante backtest; il completamento dei passaggi è ancora assente quando l'unità del valore originale è ambigua; non vengono inventati zeri o conversioni. L'efficienza sulle parate con pochi tiri affrontati va letta insieme a minuti e campione. Lo storico più ampio sarà utile per calibrazione e valutazione successive.

Evidenze: [audit precedente](player-form-audit-2026-11-17.md), [preparazione](form-v3-preparation-2026-11-17.json), [HTTP Forma](form-v3-http-2026-11-17.json), [HTTP e piani](form-v3-http-extra-2026-11-17.json), [browser](form-v3-browser-2026-11-17.json), [inventario](form-v3-inventory-2026-11-17.json).

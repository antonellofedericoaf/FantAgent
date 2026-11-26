# Analisi delle formazioni: funzionamento e miglioramenti proposti

## Cosa calcola oggi

Il modello standard combina titolarità nelle ultime 5 partite (50%), titolarità nelle ultime 10 (20%), presenze nelle ultime 10 (15%) e quota di minuti nelle ultime 10 (15%). Le osservazioni hanno pesi di recenza progressivi: 1, 0,90, 0,80, 0,70, 0,55, 0,45, 0,35, 0,28, 0,22, 0,18. I dati della stagione precedente e di un'altra squadra hanno peso ridotto. Un'indisponibilità attiva verificata porta la stima finale a zero. Questi valori sono stime euristiche: non sono probabilità calibrate su un campione di validazione.

La seconda formazione pesa al 60% le ultime 3 partite e al 40% le ultime 5. Dentro ciascuna finestra conta titolarità 55%, presenze 15%, minuti 30%. Entrambe le viste usano gli stessi candidati, disponibilità e vincoli tattici: cambiare i pesi non implica cambiare undici nomi. Lazio e Milan nella verifica attuale hanno gli stessi undici nelle due viste.

La selezione esclude indisponibili, campioni senza partite nella squadra corrente e calciatori sotto il 20% di impiego nella finestra considerata. Riempie prima i ruoli meno coperti, scegliendo in modo sequenziale. Il ruolo naturale precede quello secondario, che precede l'adattamento del ruolo generico; soltanto dopo vengono confrontati probabilità e affidabilità. Un ruolo naturale riconosciuto può quindi far preferire un calciatore con pochi minuti a uno più utilizzato ma classificato in modo meno preciso.

## Modifiche già applicate

- Il modulo parte dall'ultima formazione realmente documentata, mantenendo le alternative storiche come evidenza. L'Inter resta nel 3-5-2 dell'8 novembre; non passa al 3-4-2-1 soltanto per riempire i posti.
- Identità canoniche impediscono di selezionare due alias dello stesso calciatore.
- Gli indici dei posti preservano la posizione sul campo quando manca un candidato. L'Inter ha dieci nomi ammissibili: il secondo posto in attacco mostra **Attaccante da confermare**. Non viene promosso Lavelli con appena il 2,5% dei minuti della finestra recente.
- Il confronto editoriale si aggiorna alla consultazione, fuori dalla cache statistica: confronta stessa squadra, avversario, sede e orario della prossima gara. Segnala chi compare nelle probabili e manca da uno o entrambi i modelli. Non cancella automaticamente un infortunio.
- Le probabili sono state recuperate dopo aver corretto i lettori: dieci gare, venti undici. Il caso Zaccagni inizialmente citato derivava da probabili vecchie, come chiarito dall'utente; non dimostra un rientro.

## Casi osservati

Per Terracciano Filippo, il campione esaminato mostra circa 26,4% di stima standard e 30,9% dei minuti nelle ultime cinque. La preferenza del ruolo naturale e profili tattici troppo generici spiegano perché possa comparire davanti a un'alternativa più credibile. Terracciano Pietro è un altro calciatore, portiere: i casi non vanno confusi.

Per Thuram, Bonny e Lautaro le segnalazioni di indisponibilità aperte nei dati impediscono la selezione statistica. La probabile editoriale aggiornata include Thuram: ora lo scostamento è visibile e richiede una verifica delle evidenze di disponibilità, non l'invenzione di una data di guarigione.

I dati puntuali e gli undici sono in [analysis-algorithm-audit-2026-11-17.json](analysis-algorithm-audit-2026-11-17.json).

## Proposte da approvare prima di cambiare la selezione

1. **Disponibilità datata:** distinguere assenza confermata, dubbio e possibile rientro; evidenziare quando una segnalazione aperta è smentita da una presenza successiva o da nuove notizie documentate. Per i rientranti usare anche le partite precedenti all'assenza, senza equiparare una voce editoriale a una certezza medica.
2. **Ruoli osservati:** privilegiare posizione e lato realmente occupati negli ultimi undici ufficiali, con data e numero di osservazioni. Il ruolo generico API resta un ripiego. Questo evita di trattare automaticamente un centrale come esterno.
3. **Assegnazione complessiva:** sostituire la scelta sequenziale con un'ottimizzazione dei dieci posti di movimento, bilanciando impiego, ruolo e adattamento. Vincolare portiere, unicità e copertura; mantenere espliciti i posti senza candidati attendibili.
4. **Due viste con scopi chiari:** distinguere previsione della prossima gara e undici osservato più recente, oppure mantenere standard/recente mostrando sovrapposizione e differenze. Non forzare cambi soltanto per rendere diversi i campetti.
5. **Verifica temporale:** confrontare le previsioni salvate prima del calcio d'inizio con le formazioni ufficiali successive; misurare precisione dei titolari, ruoli corretti e Brier score prima di calibrare nuovi pesi.

Le proposte 1–5 non sono ancora applicate alla scelta dei titolari: resta rispettata la richiesta di esaminarle prima.

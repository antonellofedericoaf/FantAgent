# Verifica Forma calciatori e risultati precalcolati

17 novembre 2026, dati locali rilevati alle 13:57 CET. Analisi di codice, database
e cache; simulazioni eseguite in memoria. Punteggi pubblicati, algoritmi e
configurazione restano invariati. [Evidenze JSON](player-form-audit-2026-11-17.json).

## Risultato e problemi prioritari

Riprodotto il valore 87,5 di Saelemaekers. E un indice di rendimento relativo tra
pari ruolo, non una misura della condizione fisica o una probabilita di giocare.
La dicitura “Forma Serie A” nasconde che il campione e stagionale.

| Caso | Punteggio | Campione effettivamente usato | Titolarita | Affidabilita |
| --- | ---: | --- | ---: | ---: |
| Saelemaekers Alexis, ID 423 | 87,5 | 2 presenze, 55 minuti, su 3 gare Milan selezionate | 0 partenze | 2,8% |
| Samardzic Lazar, ID 70 | 86,9 | 3 presenze, 82 minuti, su 3 gare Atalanta selezionate | 0 partenze | 5,7% |

Problemi verificati:

1. **Calendario incompleto.** Il confronto e esatto con “Serie A”. Delle 110 gare
   concluse API, 54 hanno questa etichetta e 56 “Serie A (Italia)”, che vengono
   escluse. La normalizzazione della scheda unica non e applicata a questo servizio.
   L'ultima gara considerata per Milan/Atalanta risale all'11/12 ottobre anziche
   all'8 novembre. I campioni delle squadre diventano disomogenei.
2. **Esposizione stagionale minima troppo bassa.** Bastano 45 minuti in tutta la
   stagione. La bassa affidabilita e mostrata separatamente e non impedisce di
   occupare i primi posti con poche presenze.
3. **Disponibilita assente dal calcolo.** ACTIVE significa attivo nell'anagrafica,
   non disponibile per la prossima partita. Forma non legge infortuni, squalifiche
   o convocazioni. Per Saelemaekers il DB contiene un episodio Diretta aperto e
   assenze API per infortunio alla caviglia; il Milan ha comunicato l'intervento
   il 13 ottobre. Il profilo API riporta `injured=false`: esistono quindi segnali
   discordanti e il solo flag anagrafico non basta a risolverli.
4. **Metriche mancanti.** Nei 3.489 record giocati API della stagione,
   `passes_completed` non e valorizzato nemmeno una volta; passaggi tentati presenti
   in 3.466. La precisione prevista dal modello e sempre esclusa. Il grezzo
   `passes.accuracy` e conservato: unita e rappresentazione vanno verificate per
   endpoint prima di convertirlo, senza inventare completati o zeri.
5. **Andamento poco trasparente.** Il delta usa un secondo punteggio corrente con
   riferimento comune al precedente. La prima colonna mostra invece uno score
   normalizzato separatamente. Mancano periodo, unita e spiegazione della differenza.

## Prova del solo filtro corretto, senza cambiare il sito

| Caso | Presenze/minuti stagionali API | Partenze | Score simulato | Affidabilita | Minuti ultime 5 |
| --- | --- | ---: | ---: | ---: | ---: |
| Saelemaekers | 4 / 185, su 11 gare | 2 | 87,7 | 7,1% | 0 |
| Samardzic | 9 / 389, su 11 gare | 4 | 69,3 | 25,9% | 102, con 1 partenza |

Samardzic ha alcune partenze stagionali: l'impiego recente ridotto emerge dalle
ultime cinque gare. Correggere il calendario non basta per Saelemaekers, che resta
alto sul rendimento storico. Entrambi sono gia esclusi dalla Forma consolidata
ultime cinque per la soglia di 225 minuti. L'ultima presenza API di Saelemaekers e
il 20 settembre; il filtro difettoso la faceva risalire al 28 agosto.

## Come funziona oggi: dati e finestre

Versioni: `player_form_v2_api_coverage` e `serie_a_incremental_v2_api_coverage`.
Input: statistiche individuali API-Football, partite concluse della stagione,
ambito club, squadra verificata dalle formazioni del fornitore, anagrafica ACTIVE.
Una riga per calciatore/squadra/gara; nei duplicati si preferiscono piu metriche note.
Gare successive alla data obiettivo escluse con confronto temporale stretto.
Il ruolo e quello API anagrafico, non necessariamente Classic o Mantra.

| Modalita | Finestra | Minuti minimi | Andamento |
| --- | --- | --- | --- |
| Forma consolidata | Ultime N gare della squadra | 45 × N nella finestra | Ultime N contro le N precedenti; stesso minimo in entrambe |
| Forma Serie A | Stagione finora, con filtro etichetta difettoso | 45 nell'intera stagione | Stagione corrente contro stessa stagione senza l'ultima gara della squadra |

La consolidata applica il criterio “club”: il calendario API locale oggi e Serie A,
ma il codice non impone un ulteriore filtro di campionato. Le finestre UI sono
3/5/8/10/15/30: minimi 135/225/360/450/675/1.350 minuti. API: N da 1 a 30, default 5.
Il trend consolidato richiede almeno 2N gare della squadra. Si contano le gare
della squadra, non le ultime presenze personali. Serie A non usa il selettore N,
che viene nascosto nell'interfaccia. Non ci sono un decadimento temporale o una
ponderazione per la forza dell'avversario nella formula attuale.

## Metriche e pesi

Pesi effettivi normalizzati prima di escludere metriche mancanti; percentuali
arrotondate. Piccole differenze dalla somma 100 dipendono dall'arrotondamento.

| Indicatore | Portieri | Difensori | Centrocampisti | Attaccanti |
| --- | ---: | ---: | ---: | ---: |
| Rating medio API | 46,67 | 27,78 | 27,78 | 27,78 |
| Parate /90 | 53,33 | — | — | — |
| Contrasti /90 | — | 22,22 | — | — |
| Intercetti /90 | — | 22,22 | — | — |
| Duelli vinti /90 | — | 16,67 | — | — |
| Gol + assist /90 | — | 11,11 | — | — |
| Passaggi chiave /90 | — | — | 22,22 | 11,11 |
| Precisione passaggi | — | — | 16,67 | — |
| Contrasti + intercetti /90 | — | — | 11,11 | — |
| Assist /90 | — | — | 11,11 | 16,67 |
| Gol /90 | — | — | 11,11 | 27,78 |
| Tiri in porta /90 | — | — | — | 16,67 |

Pesi grezzi, nell'ordine dei dizionari del servizio:
P: voto 0,35, parate 0,40;
D: voto 0,25, contrasti 0,20, intercetti 0,20, duelli 0,15, contributi 0,10;
C: voto 0,25, chiave 0,20, precisione 0,15, difesa 0,10, assist 0,10, gol 0,10;
A: voto 0,25, gol 0,25, assist 0,15, in porta 0,15, chiave 0,10.
Sommano 0,75 per P e 0,90 per gli altri ruoli e vengono normalizzati.

Calcolo per ciascun calciatore:

- Rating: media aritmetica delle gare con rating noto e minuti positivi;
  non e ponderato per i minuti della singola presenza.
- /90: `90 × somma eventi / somma minuti delle gare con quella metrica nota`.
- Gol+assist e contrasti+intercetti richiedono entrambi i valori nella stessa gara.
- Precisione: `100 × completati / tentati` nelle gare con entrambi noti.
- NULL resta sconosciuto; uno zero osservato resta zero.
- Esposizione T: minuti con osservazione valida, limitati a `90 × gare squadra`.
- Solo le metriche /90 sono avvicinate alla media del ruolo, ponderata per T,
  con precedente fisso di **225 minuti**, anche quando N cambia:
  `corretto = (valore /90 × T + media ruolo × 225) / (T + 225)`.
- Percentile per indicatore corretto, tra pari ruolo:
  `100 × (valori inferiori + 0,5 × valori uguali) / numero valori`.
  Il calciatore e incluso. Parita ricevono lo stesso punteggio; un unico caso vale 50.
- Score: media pesata dei percentili disponibili, riproporzionando i pesi esclusi.
  Arrotondamento finale a un decimale.

E un indice composito relativo 0–100, non percentuale di successo, titolarita o
voto assoluto. Nel trend si usano solo indicatori noti in entrambi i periodi e
il riferimento include entrambe le finestre del medesimo ruolo.

### Scomposizione dell'87,5 di Saelemaekers

| Componente | Percentile | Peso realmente applicato |
| --- | ---: | ---: |
| Rating medio | 73,8 | 38,46% |
| Passaggi chiave /90 | 95,5 | 30,77% |
| Contrasti + intercetti /90 | 94,0 | 15,38% |
| Assist /90 | 98,8 | 15,38% |

Precisione e gol /90 sconosciuti, quindi esclusi. Chiave /90 usa 31 minuti;
assist e difesa 55. La media pesata produce 87,5. Infortunio, assenza recente e
zero partenze non sono termini della formula.

## Affidabilita, impiego e Andamento

Con n gare squadra, E=90n, Tj minuti osservati per indicatore e wj pesi normalizzati:

`Affidabilita = 100 × somma[wj × min(1,Tj/E) × min(1,Tj/225)] / somma(wj)`.

Un indicatore mancante contribuisce zero alla copertura, ma non viene trasformato
in uno zero di rendimento. L'affidabilita misura copertura/esposizione, non una
probabilita statistica di correttezza e non e moltiplicata per lo score.

Partenze = numero di righe con `starter=true`; percentuale = partenze/gare squadra.
Le presenze comprendono gli ingressi con minuti positivi. Frequenza impiego =
presenze/gare squadra, pubblicata solo quando l'evidenza di partecipazione copre
tutte le gare; altrimenti resta NULL con una copertura separata. Samardzic ha
100% di frequenza nel campione difettoso, ma zero partenze: sono concetti diversi.
Non e una probabilita calibrata per la prossima giornata.

**Serie A:** Andamento confronta stagione corrente con la stessa stagione senza
l'ultima gara della squadra. Si costruisce una distribuzione comune prima/dopo,
con i soli indicatori disponibili in entrambi. `delta = corrente confrontabile - precedente`.
Delta arrotondato a 0,1: positivo sale, negativo scende, zero stabile; manca una
soglia per distinguere un movimento piccolo da uno rilevante. Dati mancanti danno
“campione insufficiente”. Per Samardzic: score pubblico 86,9; precedente 85,2;
corrente confrontabile 85,7; delta mostrato +0,5. Non si deve sottrarre 85,2 da 86,9.
L'ultima gara considerata qui e del 12 ottobre a causa del filtro.

**Consolidata:** confronta N gare recenti con N precedenti, richiedendo 45N minuti
in entrambe. Anche qui la normalizzazione per il confronto condivide i due periodi;
il gruppo di ammissione del trend puo differire da quello della classifica senza
trend. Le colonne di finestre o gruppi differenti non sono confronti assoluti.

MV/Fantamedia Fantacalcio.it, QI, QA, variazione quotazione e scenari FV sono
informazioni affiancate: non entrano nei pesi di Forma. Le righe Fantacalcio.it
vengono selezionate dall'ultimo import antecedente alla data obiettivo, con
identita e squadra coerenti. Non esiste oggi un termine di bonus atteso validato.

## Cache: cosa esiste oggi

Forma, Analisi e Affari usano gia `DerivedResultService` e salvano il risultato
in PostgreSQL. Chiave: versione algoritmo + tipo calcolo + parametri. Revisione
input aggiornata da trigger sulle tabelle calcistiche, comprese disponibilita e
quotazioni. Anche un'importazione che riscrive metadati puo invalidare la revisione.
Un risultato valido viene letto dal DB; una mancanza, revisione diversa o cambio
di giorno Europe/Rome esegue il calcolo nella richiesta. Scadenza giornaliera anche
senza nuovi dati; le versioni cache oltre sette giorni vengono ripulite.

Esiste un servizio di preparazione in background: controllo ogni 60 secondi,
attesa di almeno 60 secondi senza modifiche osservate, lock DB e tentativi successivi
per lavori falliti. Prepara Forma 5 senza trend, Serie A senza direzione, Affari e
analisi squadra. E limitato alla stagione corrente, salvo configurazione.

Problemi verificati:

- Le squadre da preparare sono ricavate da `teams.league='Serie A'`, un metadato
  incompleto. Oggi viene individuata solo **Napoli**, contro 20 squadre del calendario.
- Nelle chiavi controllate sono presenti 2 analisi su 20, una preparata e altre
  richieste precedentemente; le 18 mancanti richiederebbero elaborazione al click.
- Delle 18 combinazioni UI finestra/trend consolidate, solo 2 sono in cache;
  il lavoro automatico ne prepara una sola. Serie A ha 2 varianti su 3 memorizzate.
- L'invalidazione e globale: un dato non pertinente puo far scadere risultati
  di altre pagine/stagioni. Non c'e una pubblicazione di snapshot allineata alla
  conclusione dell'intero import; si osservano le transazioni gia confermate.
- Il lock del calcolo su richiesta e locale al processo; con piu processi server
  non garantisce da solo la deduplicazione delle elaborazioni.

I limiti Basic vengono applicati ai dati derivati; memorizzare la classifica
completa non autorizza a mostrarla interamente a Basic. Oggi Analisi consuma la
quota utente anche su una lettura dalla cache: e una regola di accesso distinta
dal costo del calcolo. Eventuali cambi di questa regola richiedono una decisione
di prodotto separata.

## Modifiche consigliate, nell'ordine

1. Correggere il filtro competizione in Forma e il censimento squadre nella
   preparazione, con test dei dati misti “Serie A” / “Serie A (Italia)”.
2. Rinominare le viste: **Forma recente, ultime N gare** e **Rendimento stagionale**.
   Rendere visibili periodo, minuti, copertura, ultima presenza e data dati.
3. Disponibilita distinta e riferita alla prossima gara: disponibile,
   indisponibile, da verificare, con motivo/fonte/data. Sospensione e infortunio
   sono diversi. Non basta una vecchia assenza ne un singolo flag `injured=false`.
   L'API distingue assenza per una gara e dubbio; l'assenza di un record non prova
   automaticamente disponibilita. Le segnalazioni discordanti vanno evidenziate.
4. Classifica principale recente con il minimo gia esistente 225 minuti/5 gare
   e requisito di copertura da validare. Per chi non raggiunge il minimo:
   **non valutabile / pochi minuti**. Per i lungodegenti: storico consultabile e
   avviso indisponibilita, senza trasformare arbitrariamente la capacita in zero.
   Una sezione subentranti puo valorizzare buone prestazioni con poco impiego.
5. Separare rendimento e impiego: minuti recenti, partenze e quota minuti squadra.
   Per un indice di utilita fantacalcio combinare disponibilita e impiego atteso
   solo in una misura separata, con pesi verificati sui dati storici.
6. Rendere Andamento **Delta forma: ultime N contro N precedenti**, con date e
   punti espliciti, riferimenti omogenei e soglia di rilevanza da validare.
   Non confrontare colonne costruite su scale diverse. Dati insufficienti restano
   tali; un lungo assente non e “stabile” nella forma recente per assenza di novita.
7. Verificare campi mancanti e unita dei passaggi prima di cambiare i pesi.
   Valutare rating pesato per minuti e indicatori per ruolo: per i portieri il
   solo numero di parate puo premiare chi subisce molti tiri. Nuove soglie e pesi
   vanno confrontati con una base semplice su periodi cronologici separati.
   Nel backtest servono rose e disponibilita storiche, non l'ACTIVE anagrafico odierno.

## Precalcolo proposto per Forma, Analisi e Affari

L'idea di calcolare dopo l'import e leggere al click e corretta. A parita di
input, versione del modello e data di riferimento il risultato e riutilizzabile.
La cadenza settimanale puo essere il momento principale; infortuni, squalifiche,
partite infrasettimanali, rettifiche e nuove quotazioni richiedono aggiornamenti
aggiuntivi quando cambiano gli input pertinenti.

| Funzione | Quando preparare/aggiornare | Cosa fa il click |
| --- | --- | --- |
| Forma | Statistiche nuove/corrette, ruoli/rose, regole; disponibilita aggiornata per la presentazione | Legge snapshot e applica filtri/paginazione |
| Analisi | Statistiche, rose, moduli osservati, disponibilita, prossimo incontro o sua scadenza temporale | Legge analisi della squadra e applica le autorizzazioni |
| Affari e plusvalenze | Quotazioni, statistiche, storico prezzi e altri input effettivamente usati | Legge classifica memorizzata e applica limiti del piano |

Flusso suggerito:

`Import concluso → versione input → coda calcoli → verifica → pubblicazione atomica → letture`.

- Registrare import/lavori persistenti e deduplicare i lavori anche tra processi.
- Preparare le 20 squadre dal calendario ufficiale e almeno tutte le finestre e
  varianti visibili della Forma, condividendo le letture dei dati dove possibile.
- Conservare una versione pronta finche la nuova non e completa. Durante un import
  parziale mostrarne lo stato e non sostituire un risultato valido con un calcolo
  incompleto. Un eventuale snapshot parziale deve dichiarare la copertura.
- Chiave: tipo, stagione, parametri canonici, versione modello, revisione degli
  input pertinenti e riferimento temporale quando necessario. Evitare il ricalcolo
  globale a mezzanotte per i risultati che non dipendono dal trascorrere del tempo.
- Per Analisi o disponibilita con scadenze temporali prevedere validita fino al
  prossimo evento pertinente: un giorno diverso puo contare anche senza nuovi file.
- Al click leggere, filtrare e paginare; se una variante manca, accodarla e mostrare
  “preparazione in corso” o l'ultima versione con data esplicita. Niente lavoro
  pesante duplicato a ogni richiesta.
- Mostrare “dati al”, “calcolato il”, campione, periodo e stato aggiornamento.
- Mantenere autorizzazioni e limiti Basic dopo il recupero del risultato condiviso.

La cache attuale e una buona base, ma la preparazione incompleta e la scadenza
giornaliera impediscono di affermare che tutto oggi sia gia pronto prima del click.
La modifica infrastrutturale non richiede di inventare una nuova formula Forma.

## Appendice: tutti i parametri delle simulazioni QA affiancate

Queste colonne non modificano Forma. Sono scenari euristici, non una replica
certificata delle regole di quotazione e non probabilita calibrate.
Versione: `qa_scenarios_v1.3_heuristic`.

Scenari `(voto base, fantavoto FV)`:
5,5=(5,5;5,5), 6=(6;6), 6,5=(6,5;6,5), 7=(7;7),
6+assist=(6;7), 6,5+assist=(6,5;7,5),
6,5+gol=(6,5;9,5), 7+gol=(7;10), 7+gol+assist=(7;11).
Il voto base e metadato descrittivo; i passaggi numerici seguenti usano FV.

| Ruolo Classic | b | s | r | t | d | Soglia QI paracadute |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| P | 3,9704 | 0,0631 | 1,3410 | 0,1277 | 70,8763 | 14 |
| D | 4,3628 | 0,0884 | 2,4599 | 0,0691 | 16,7357 | 12 |
| C | 4,3086 | 0,0945 | 2,5101 | 0,0772 | 20,4998 | 16 |
| A | 5,2720 | 0,0835 | 1,4844 | 0,1359 | 49,3316 | 24 |
| Ruolo non noto | 4,55 | 0,085 | 2,10 | 0,09 | 30 | Nessuno |

Con q=QA attuale, k=presenze Fantacalcio e FM=fantamedia:

1. Atteso `V = b + q × s`; resistenza `R = r + q × t`.
2. `step1 = (FV-V)/R`; se negativo moltiplicare per `1+q/d`.
3. `nuovaFM = (FM×k + FV)/(k+1)` se k>0 e FM nota, altrimenti FV.
4. Se k+1>=5: `step2=(nuovaFM-V)×0,18×min(1,(k+1)/10)`; altrimenti zero.
5. QA grezza = q+step1+step2, limitata a 1–60.
6. Arrotondare all'intero inferiore se la frazione e <=0,50, al superiore altrimenti.
7. Se QI raggiunge la soglia del ruolo: minimo `floor(QI/2)`; limite finale 1–60.
8. Variazione = QA pubblicata simulata − QA attuale intera.

Senza QA gli scenari sono assenti; senza QI si usa QA anche come valore iniziale;
senza presenze si usa k=0. Non vanno presentati come prezzi futuri certi.

## Verifica e riferimenti

70 test esistenti passati (2 warning), sui modelli Forma, cache e preparazione.
Coprono diverse proprieta della formula; non coprivano i difetti specifici rilevati
qui. Vanno aggiunti casi per le etichette miste, gli infortunati/assenti, la copertura
insufficiente, i delta su scale omogenee e la preparazione delle 20 squadre.
Nessun import statistico API-Football, acquisto, modifica delle quote Basic o
cambiamento dei risultati di produzione e stato eseguito durante l'audit.

Codice: `app/services/player_form_service.py`, `serie_a_incremental_form_service.py`,
`derived_result_service.py`, `derived_result_warmup_service.py`, `app/web/main.py`,
`app/web/static/player_form.js`.

Fonti esterne per verificare i segnali, senza sostituirli con supposizioni:

- [AC Milan, comunicato Saelemaekers del 13 ottobre 2026](https://www.acmilan.com/it/news/articoli/media/2026-10-13/comunicato-ufficiale-alexis-saelemaekers).
- [API-Football, documentazione Injuries](https://www.api-football.com/documentation_v3#tag/Injuries): distingue Missing Fixture e Questionable, entrambi riferiti al contesto della gara.

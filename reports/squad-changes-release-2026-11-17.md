# Modifica rose, applicazione proposte e stelle — 17 novembre 2026

## Comportamento

Il vecchio pulsante «Salva i cambi», che aggiornava i dati della rosa senza offrire una selezione modificabile, è sostituito dal flusso **Modifica rosa → Salva modifiche / Annulla**. I nomi della lega e della squadra sono modificabili dentro l'editor. Il budget iniziale rimane invariato.

L'editor mostra inizialmente i giocatori della rosa con checkbox per rimuoverli. «Mostra il listone per aggiungere calciatori» apre il listone filtrabile e paginato. Il contatore espone numero per ruolo, QA e crediti dopo i cambi. Una bozza non aggiorna il database; Annulla ripristina la rosa precedente. Occorre completare 3 portieri, 8 difensori, 8 centrocampisti e 6 attaccanti per salvare. Valutazione e proposte si riattivano dopo il salvataggio.

Ogni proposta in **Valuta rosa** e **Trova le combinazioni** presenta **Applica e salva questi cambi**. Il pulsante aggiorna la stessa rosa, ricarica i giocatori e ricalcola la valutazione. Le altre proposte vengono sostituite da quelle relative alla nuova rosa.

## Integrità

Il nuovo endpoint POST `/api/fantacalcio/squad/saved/{id}/apply-changes` accetta esclusivamente ID in uscita, ID in entrata e versione della rosa. Prezzi e saldo sono ricavati dal listone locale; il client non decide i crediti. Il servizio verifica proprietà, unicità, appartenenza dei giocatori in uscita, nuovi acquisti, ruoli e budget.

L'aggiornamento blocca la riga della rosa e verifica `updated_at` prima delle scritture. Membri, crediti e storico dei movimenti vengono aggiornati nella stessa transazione. Una proposta o una modifica manuale basata su una versione precedente riceve HTTP 409. Due invii simultanei non possono applicare due volte la stessa operazione. Non servono nuove migrazioni né chiamate al provider.

## Giudizio della rosa

La valutazione restituisce `quality_review`, con stelle, titolo e descrizione dei reparti più forti e con maggiori margini di crescita. Lo score medio 0–100 è convertito in scala 0,5–5, arrotondata alla mezza stella più vicina, con minimo 0,5 e massimo 5. La trasformazione usa il modello già esistente e non modifica score, ottimizzazione o benchmark. Le rose incomplete ricevono una descrizione provvisoria.

La UI mostra cinque stelle con riempimento intero o a metà, il valore numerico e un'etichetta accessibile. Il nuovo giudizio sostituisce la precedente opinione generica nella scheda, evitando due classificazioni differenti dello stesso risultato.

## Verifiche

**279 test e 20 subtest passati**. Sintassi JavaScript, compilazione Python e diff check conclusi. Chromium desktop/mobile: applicazione da valutazione, applicazione da obiettivo, controllo saldo e storico, modifica manuale, Annulla, salvataggio e successiva valutazione con 3,5 stelle. Nessun errore JavaScript rilevato.

HTTP: anonimo 401, Basic 403, rifiuto dell'accesso alle rose altrui, operazioni non valide senza scritture, due richieste simultanee con esiti 200/409, rifiuto di rosa incompleta e modifica obsoleta. Usate e poi eliminate soltanto rose temporanee create per questi test.

[Evidenze browser](squad-changes-browser-2026-11-17.json) · [Evidenze HTTP](squad-changes-http-2026-11-17.json) · [Scheda stelle](squad-quality-card-2026-11-17.png)

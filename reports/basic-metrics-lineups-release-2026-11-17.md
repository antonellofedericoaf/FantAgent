# Rilascio locale: piani, statistiche e probabili formazioni

## Probabili e confronto con Analisi

Il calendario locale genera le gare di Serie A dei successivi sette giorni. I vecchi record SofaScore sono esclusi; eventuali appuntamenti API-Football prevalgono sui segnaposto di altre fonti. Sono ora presenti le dieci gare della 12ª giornata, con venti undici recuperati.

Per ogni gara si conserva solo evidenza editoriale riferita alla stessa coppia casa/trasferta e, quando pubblicato, allo stesso orario. Articoli vecchi, date future, altre partite e indisponibilità del sito non producono percentuali. Le otto colonne rimangono visibili: la cella senza evidenza mostra **–**. SOS Fanta, Gazzetta e Fantacalcio.it sono state lette nei loro formati attuali. Gli altri siti contribuiscono soltanto quando il lettore trova una formazione utilizzabile per quella gara.

Corretto l'errore che interpretava il `time` della partita SOS Fanta come data di pubblicazione. Gazzetta usa la data di aggiornamento italiana, con fuso Europe/Rome. Un aggiornamento senza nuovi undici salva l'esito del controllo e archivia la vecchia pubblicazione; un errore di rete completo conserva l'ultima cache con un avviso. Il pulsante ha stato di caricamento ed esito leggibile. Il confronto con Analisi avviene fuori dalla cache statistica e non annulla automaticamente infortuni.

L'audit del modello, il caso Terracciano, le due formazioni e le proposte da valutare prima di cambiarne i criteri sono in [analysis-review-2026-11-17.md](analysis-review-2026-11-17.md).

## Basic, Premium e amministrazione

Crea rosa e Valuta rosa sono visibili a Basic. Le prove sono per account, non giornaliere, e sono controllate dal server anche nelle chiamate dirette.

| Funzione Basic | Limite iniziale |
| --- | ---: |
| Analisi | 3 al giorno, ora italiana |
| Forma calciatori | 7 calciatori nell'anteprima |
| Affari e Plusvalenze | 7 risultati |
| Probabili formazioni | 1 partita |
| Creazione rosa | 1 per account |
| Salvataggio nuova rosa | 1 per account |
| Valutazione rosa | 1 per account |
| Consiglio di scambio | 1 per account, condiviso fra valutazione e suggerimenti mirati |

Errori di calcolo o validazione restituiscono il tentativo; eliminare una rosa non azzera la prova. Modificare la rosa già salvata e applicare una proposta ricevuta resta possibile. Una seconda creazione bloccata non cancella la prima rosa ancora da salvare. Premium/admin non hanno questi limiti; due creazioni Premium successive hanno prodotto varianti diverse da 25 calciatori.

Il prezzo iniziale è **8,99 €/mese**. In **Impostazioni → Piani, prezzo e limiti Basic**, soltanto admin può cambiare prezzo e tutte le otto soglie. Il prezzo viene letto anche nel checkout; valgono i nuovi acquisti, senza modificare abbonamenti preesistenti. Stripe non è configurato in questo ambiente: acquisto disabilitato e nessun pagamento reale eseguito. La pagina “Cosa cambia per le tue scelte” comprende ora anche le due funzionalità rosa.

## Rose attuali e identità

L'ammissibilità Serie A è separata dallo storico e verificata con tutte le venti rose correnti del provider, recenti e complete. Un calciatore escluso resta nel database e potrà tornare ammissibile. Le rose nuove e i suggerimenti in ingresso usano soltanto giocatori verificati; una rosa storica può continuare a mostrare i suoi vecchi membri. Di Gregorio e la quotazione Oyono J. non entrano nelle nuove proposte. La quotazione di Jeremy Oyono è stata separata da Anthony.

Riconciliati in questa lavorazione 91 record duplicati in 72 gruppi, con backup, manifest e alias degli ID originari. Compresi Spence, Anguissa, Nico Paz e Mendy. Per Mendy il nome esteso manca nel profilo API: verificati invece rosa ufficiale del Cagliari, maglia 31 e numerose presenze corrispondenti. Le piccole discrepanze fra minuti dei provider sono annotate nel piano di verifica manuale. Fonti: [profilo ufficiale Cagliari](https://cagliaricalcio.com/giocatore/paul-mendy/), [profilo Opta di Nico Paz](https://theanalyst.com/players/4596/nico-paz).

Il controllo aggiornato comprende 2.127 record con iniziali e lascia 105 possibili corrispondenze non confermate: sono segnalazioni da verificare, non 105 duplicati accertati. Il controllo delle iniziali non fonde tutti i cognomi simili: i casi senza dati completi o con identità/ruoli conflittuali rimangono da verificare. Il nuovo controllo delle presenze richiede più gare coincidenti, minuti informativi e assenza di contraddizioni; le sole iniziali non bastano.

## Statistiche individuali e Forma

Nel dettaglio di ogni partita sono più espliciti passaggi totali e chiave, dribbling tentati/riusciti, duelli totali/vinti/persi e percentuale vinta, falli commessi/subiti. I dati erano in parte già presenti nei dettagli avanzati: non vengono presentati come nuovi scarichi. I duelli mancanti sono ricavati dal totale meno i vinti soltanto con valori validi. La percentuale aggregata usa le sole righe che hanno entrambi i dati. `null` resta distinto da zero; non si inventano passaggi completati da un campo ambiguo.

Forma v5 usa anche dribbling riusciti, duelli e falli con pesi per ruolo e minuti effettivamente coperti. Le regole già approvate di disponibilità, campione minimo e confronto adattivo restano attive. I portieri mantengono i pesi precedenti. Il pool delle rose riusa lo snapshot Forma preparato e viene invalidato dagli import e dalle riconciliazioni.

## Verifiche e artefatti

- Migrazioni 044 e 045 applicate; AGENTS.md esistente preservato.
- Compilazione Python e sintassi dei sette JavaScript modificati verificate.
- 359 test mirati e 30 subtest passati; controlli HTTP di autenticazione/ruoli e prove browser Basic/admin completati. Mendy compare una sola volta nel riepilogo Cagliari e i tre vecchi ID aprono lo stesso profilo.
- 31 cache preparate da dati locali dopo la riconciliazione Mendy: Forma, Affari, venti Analisi e pool rose. Le revisioni dei dati ne invalidano la lettura quando necessario.
- [Prova Basic](basic-trial-browser-2026-11-17.json), [controlli HTTP](basic-metrics-http-2026-11-17.json), [probabili nel browser](editorial-browser-2026-11-17.json), [preparazione snapshot](basic-metrics-preparation-2026-11-17.json).

Le verifiche sono locali, non prove di carico o un rilascio pubblico. Restano configurazione Stripe/SMTP/dominio, verifiche di produzione e l'approvazione delle nuove proposte di selezione tattica descritte nell'audit.

# Importazioni, automazioni e probabili formazioni completate — 27 novembre 2026

L'utente conclude il lavoro per questa settimana e chiede di salvare il punto di ripresa e tutte le modifiche su Git. Richieste completate; nessun intervento funzionale ancora pendente. Alla prossima sessione leggere questo checkpoint e concordare il nuovo lavoro, senza ripetere acquisizioni o ricalcoli già eseguiti.

## Importazioni e automazione

Pagina Importazioni riorganizzata con un aggiornamento quotidiano a fonti selezionabili: API-Football, SofaScore, Diretta, probabili formazioni; Fantacalcio.it facoltativo. Default: ultimi 7 giorni, massimo 3 partite recenti per squadra, budget 120 richieste API-Football. API recenti con cache, calendario, rose, trasferimenti, infortuni e coppe/amichevoli selezionabili, senza backfill delle carriere. Diretta conserva il proprio incrementale e le pause; il periodo recente NON limita Diretta. Recupero storico e import mirati nelle operazioni avanzate.

Comando unico: .venv/bin/python fantagent.py refresh-all --season 2026-2027. Opzioni --sources, --days, --event-limit, --max-requests. Non avviarlo automaticamente alla ripresa.

Programmi persistenti con giorni, più orari Europe/Rome, stagione corrente automatica o fissa, fonti e limiti. Modifica, pausa, eliminazione e avvio immediato. Funzionano a browser chiuso mentre il servizio è acceso; non recuperano code arretrate. Lock condivisi e slot unici impediscono duplicazioni; sovrapposizioni registrate come saltate. Esiti e log per fonte, risultati parziali conservati, arresto dei processi. API riservate admin sotto /api/admin/imports.

Migrazione 056_import_automation.sql APPLICATA e seconda esecuzione idempotente verificata. Tabelle import_schedules e import_workflow_runs. Il precedente automatismo Fantacalcio del martedì è un programma modificabile (martedì 07:00, attivo secondo configurazione precedente); nessun nuovo programma tre-volte-al-giorno attivato per l'utente. Valori iniziali FANTACALCIO_AUTO_IMPORT e FANTACALCIO_IMPORT_SEASON, poi gestione dalla pagina. Nuovo ImportScheduler sostituisce l'avvio dello scheduler settimanale nel main.

Panoramica operativa con dati della stagione, esiti reali delle fonti, freschezza, processi e prossimi programmi. L'orario nel menu descrive l'import effettivo. Menu con gruppi richiudibili e scorrimento verticale.

## Probabili formazioni

Corrette le letture di Sky, Corriere e FantaMaster; rimossi DAZN e SportMediaset. Sei fonti: Gazzetta (GAZ), Fantacalcio.it (FC), SOS Fanta (SOS), Sky (SKY), Corriere dello Sport (CDS), FantaMaster (FM).

FantaMaster usa ora il feed pubblico https://publicapi.fantamaster.it/lineups/ individuato nello script del widget: soltanto il blocco fm, percentuali prob originali, ballottaggi *_uncertain, timestamp last_updated e data della gara. Non riutilizza le altre redazioni contenute nello stesso feed. Nessuna nuova API a pagamento attivata.

Versione consenso: probable_lineups_consensus_v4_source_choices. Abbinamenti conservativi dei nomi nella stessa squadra. Fonti complete/fresche verificate per squadra e partita. Fonti assenti/incomplete/obsolete mostrano "Fonte non disponibile"; giocatore fuori dall'undici è un caso distinto. Alternative associate solo quando documentate o identificabili senza ambiguità dal confronto degli undici e dei reparti.

Tabella compatta con sigle e legenda. Valori pubblicati preservati; 100% nelle fonti qualitative significa soltanto "scelto titolare", non probabilità pubblicata né certezza. I pesi interni restano quelli del modello (titolare qualitativo 90). Ball. = ballottaggio pubblicato; Alt. = confronto degli undici. Nessuna sostituzione inventata nei casi ambigui. Una probabilità dalla panchina non conta come conferma di titolarità.

Ultima correzione approvata: intestazioni delle redazioni centrate esattamente sulle percentuali. CSS .probable-team-card thead th:nth-child(n+3) text-align:center. Cache stile index: styles.css?v=20261127-probable-alignment. Browser: differenza fra centri testo sigla/percentuale 0–0,008 px. Ctrl+F5 per ricaricare gli asset.

## Verifiche e stato operativo

18 test mirati passati: .venv/bin/python -m unittest test_probable_source_choices test_import_automation -q. Compilazione Python, node --check app/web/static/app.js e import_center.js, migrazioni, git diff --check validi. Non è stata rieseguita l'intera suite storica.

Test DB con record temporanei poi rimossi: persistenza, slot duplicati, sovrapposizioni, assenza backlog, modifica/pausa/eliminazione. Controlli HTTP non autenticato, Basic, Premium, admin e sessione sospesa sulle nuove API; browser con identità simulata solo nel test, servizi/dati reali in lettura. Nessun nuovo test del login Clerk reale.

Aggiornamenti reali delle sole probabili riusciti, tutte e sei le fonti raggiungibili. Al controllo: 10 gare, 220 titolari con percentuale FM, 192 relazioni di alternativa, quattro formazioni di squadra con una fonte non utilizzabile (44 celle esplicite). Non è stato lanciato l'import globale completo per prova.

Browser desktop 1440 e mobile 390: sigle, percentuali, alternative, fonti assenti e legenda verificati, zero errori JS e documento senza overflow. Screenshot mantenuti in data/runtime/import_review e data/runtime/probable_review; copie selezionate in reports per Git. Audit temporanei rimossi. Cache e storico operativi restano nel database/data ignorati da Git, non sono inclusi nel commit.

Server locale aggiornato su http://127.0.0.1:8000/app; ultimo PID 20771 (volatile, verificare alla ripresa). Nuovo pidfile data/runtime/web_import_center.pid, log data/runtime/web_import_center.log. Health 200. I vecchi pidfile /tmp riportati nei checkpoint precedenti possono essere obsoleti. Nessun deploy e nessuna modifica a credenziali o piani.

Branch di lavoro: develop. Questo checkpoint viene salvato insieme al codice; il riferimento del commit finale si legge con git log -1.


## Checkpoint precedenti (storico)

# Voti Diretta associati per partita e grafico interattivo del calciatore — 26 novembre 2026

Richiesta utente completata: recuperare le associazioni mancanti dei voti Diretta (E. Lulli, Y. Trepy, A. Ndiaye, G. Kulla, A. Konate e altri) e aggiungere al grafico linee selezionabili, finestre di partite, giornata sull'ascissa e bonus della gara. Solo dati locali, zero chiamate ai provider. Salvataggio Git secondo la richiesta già autorizzata.

RatingComparisonService ora conserva le identità canoniche già verificate e aggiunge associazioni in sola lettura sulla stessa partita/data/casa-trasferta, squadra, nome compatibile univoco in entrambe le direzioni, titolarità coerente e minuti distanti al massimo uno. Usa anche i profili locali per nomi composti, apostrofi HTML e iniziali. Non riutilizza una voce Diretta già assegnata a un'altra identità API e non inferisce collegamenti senza data, con omonimi, dati contraddittori o voto assente. Nessuna fusione di calciatori, rinomina o cancellazione di righe sorgente. Indici in memoria e cache limitate per normalizzare i nomi, senza query per singolo giocatore.

Recuperate 426 associazioni su28calciatori nelle due stagioni archiviate. Nella stagione2026-2027: Lulli8, Trepy4, Ndiaye2, Konate3. Kulla: nessun voto Diretta nei dati locali; le due presenze API controllate restano senza voto Diretta, senza crearne uno. Ricalcolate localmente 29.708 presenze: tutti i VT90 puri identici,122calibrati cambiano con il riferimento ora disponibile. La formula resta vt90_v4.1. Snapshot invalidati per MODEL_VERSION algorithms_v6_2_diretta_fixture_identity. Aggiunta round dal contesto VT90 nelle righe arricchite, così il grafico usa la giornata reale disponibile; niente numeri inventati.

Nuovo modulo vanillaJS player_rating_chart.js. Pulsanti con aria-pressed per API-Football/Diretta/VT90 puro/calibrato; selettore Ultime5/10/15/20/Tutte sulle presenze effettive, in ordine cronologico. Preferenze conservate tra competizioni e schede nella sessione. Giornata Gx per le fasi a giornate; etichetta originale per turni a eliminazione, data se manca il turno. Competizione/data/avversario nel dettaglio. Bonus e malus disponibili mostrati con icone e contatori, rigori come sottoinsieme dei gol; scelta della colonna con mouse/tocco/focus e Invio. Linee interrotte sui dati mancanti, singola presenza e tutte le linee spente gestite. ResizeObserver con rilascio dell'istanza precedente; ultime5 adattate al mobile, finestre lunghe scorrevoli nel proprio contenitore. Nessun overflow del documento.

Verifiche:871testPython e30subtest passati, inclusi19nuovi casi sui collegamenti; quattro contratti Node, compilazione Python, nodecheck di tutti iJS, migrazioni e pipcheck validi. BrowserChromium desktop1440 e mobile390, identità test isolate e dati/servizi effettivi: endpoint profili anon401, Basic/Premium/admin200, sospeso403; statisticheRoma confermano8VD diLulli; quattro linee, filtri5/10/Tutte, selezione tastiera,4gol diMalen allaG12, stato vuoto e preferenze fra competizioni, resize/scroll mobile, zeroerroriJS o richieste esterne. Le foto remote sono state sostituite nel solo browser di verifica, senza scaricarle; nessun nuovo test di loginClerk reale.

Report reports/diretta-rating-associations-2026-11-26.json e reports/player-rating-chart-browser-2026-11-26.json; screenshot player-rating-chart-desktop/mobile-2026-11-26.png. Backup privato data/diretta-associations-before-20261126T165507Z.json.gz (0600, ignoratoGit), script data/diretta_rating_associations_activate.py e data/player_rating_chart_browser.py. Non ripetere ricalcoli/import già completati. Server principale aggiornato PID11556, health200, pidfile/log consueti /tmp/fantagent-form-v3.pid e /tmp/fantagent-clerk-20261123.log. Nessuna nuova migrazione, modifica account/piani/credenziali/quote, nessun deploy.

## Checkpoint precedenti (storico)

# VT90 v4.1: importer selettivo AUTO_OPTA, applicazione esclusivamente offline — 26 novembre 2026

Ultima autorizzazione: «fallo senza fare chiamate a sofascore però solo con i dati che abbiamo già». COMPLETATO usando solo PostgreSQL e cache locali. Zero tentativi HTTP durante attivazione e ricalcolo (requests, curl_cffi, httpx e urllib bloccati nello script). Nessun nuovo import/provider, nessuna modifica a credenziali, quote, account o pagamenti. Salvataggio su Git secondo la richiesta precedente.

Importer: solo errorLeadToAGoal e penaltyConceded documentato da un rigore avversario negli incidenti della partita. bigChanceMissed, errorLeadToAShot e clearanceOffLine non producono più bozze né eventi speciali automatici. Normalizzazione anche delle vecchie cache, idempotente: un solo fatto per giocatore/codice, occurrence=1 indipendentemente dal contatore; raw_count conserva il dato originale. Rigori ambigui o senza prova non generano eventi automatici. Il salvataggio e l'applicazione filtrano anche i fatti vecchi. L'import prepara i voti localmente se le revisioni dei dati li hanno resi obsoleti, prima di applicare gli episodi.

AUTO_OPTA: errore portiere -0,75, errore giocatore -0,70. Rigori automatici mantengono i pesi già esistenti (-0,60 segnato, -0,30 non segnato), con stato AUTO_OPTA per distinguerli dalla conferma manuale. GRAVE/GRAVISSIMO conservano i pesi originali. Calibrazione AUTO_OPTA 15–45%, con scarto assoluto e transizione 0,8–1,2, rapporto API/Diretta 60/40; qualsiasi evento manuale GRAVE/GRAVISSIMO forza 90% puro + 10% esterni disponibili anche a saldo zero. In assenza di riferimenti esterni il voto resta puro. Le partite senza eventi speciali conservano la calibrazione standard preesistente 20–45%.

Occasioni mancate: contatore mantenuto solo come statistica locale, non come evento. Senza xG, contributo nel Livello 3 -0,10 ciascuna con tetto complessivo -0,30, sottoposto ai limiti e K_min del livello. Nessuna ulteriore penalità se esiste un gol clamoroso confermato o un rigore sbagliato. Con xG non si applica il contatore; separato il contributo dello spreco xG dalla disponibilità di xGOT, così il blocco funziona anche con xG ma senza xGOT. Nessun cambio ai bonus FVT90, IFF, selezione Analisi o formato Excel a 13 colonne.

Migrazione 055_vt90_auto_opta_policy.sql APPLICATA. Estende gravita, aggiunge vincolo parziale unico sulle righe attive di origine SofaScore per partita/giocatore/codice e revisione dei cachefact. Ritirati con soft delete e audit 574 vecchi episodi della policy; due righe erano già rimosse prima. Restano 81 AUTO_OPTA e 4 decisioni umane preservate: due GRAVISSIMO e due rigori classificati esplicitamente dall'admin. La protezione riconosce modifiche di gravità, codice, note e audit; la semplice approvazione iniziale in blocco di contatori non vale come verifica individuale. Dati sorgente e storico conservati. Migrazione collaudata dal backup in uno schema PostgreSQL isolato, interamente ROLLBACK, con quattro casi sintetici di personalizzazione e confronto del risultato con il DB operativo.

Ricalcolate 29.708 presenze delle stagioni 2025-2026 e 2026-2027; 562 righe cambiano almeno uno dei quattro voti. Tutti i 29.708 VT90 puro/calibrato persistiti riproducibili dagli input salvati. Normalizzati 120 cachefact senza HTTP. Roma-Sassuolo match4311: Malen520 ora VT90 puro7,1/calibrato7,1 e FVT90 8,1/8,1; quattro occasioni mancate pesano -0,30 nel Livello3, zero eventi speciali. Caleta-Car ora6,0/6,2, senza bonus speciali per tre clearanceOffLine. Il confronto nel report usa il backup immediatamente precedente all'intervento; non sostituire quei valori storici con il diverso valore4,6/4,8 osservato in una lettura precedente.

Verifiche:852 test Python,30 subtest,43 nuovi casi di policy; tre contratti frontend, compilazione Python, nodecheck dei JS modificati, migrazioni, pipcheck e diffcheck validi. Audit in ROLLBACK: conferma AUTO_OPTA→GRAVE aggiorna la stessa riga e usa10% esterni; rilettura locale del casoMalen crea zero eventi; doppia applicazione pending idempotente. Browser Chromium desktop/mobile con identità di test isolate, middleware e servizi effettivi: Malen corretto, editor AUTO_OPTA senza errori, anteprima manuale10%, nessun overflow documento, zero erroriJS e richieste esterne. HTTP anon401, Basic/Premium voti200 e admin403, admin200, sospeso403. Non è una nuova prova di login Clerk reale.

Server principale PID7938 su http://127.0.0.1:8000/app; pidfile /tmp/fantagent-form-v3.pid e log /tmp/fantagent-clerk-20261123.log. Backup completo privato data/vt90-import-policy-before-20261126T161953Z.json.gz, permessi0600, escluso daGit. Script locali data/vt90_import_policy_activate.py, _preserve.py, _audit.py, _migration_test.py e _browser.py; non rieseguire l'attivazione o la migrazione senza motivo. Report pubblicabili reports/vt90-import-policy-activation-2026-11-26.json, -post-audit, -migration-test, -browser e screenshot -malen/-admin/-admin-mobile. Nessun deploy. Lavoro richiesto concluso; checkpoint e codice salvati nello stesso commit.

## Checkpoint precedenti (storico)

# Statistiche completate e salvataggio Git richiesto — 26 novembre 2026

Ultima richiesta utente: «si mi torna continua e poi salva tutto su git». Ripreso il lavoro interrotto sulle Statistiche e completate le verifiche. Questo checkpoint accompagna il commit dell'intero lavoro accumulato su develop, inclusi API-Football, account/piani/Clerk/Stripe, Forma/Analisi e VT90 già presenti nel working tree. Nessun deploy.

Statistiche: snapshot condivisi versionati e cache locale per riepilogo, aggregati e statistiche per partita; preparazione dei valori predefiniti nel warmup dopo gli import. Paginazione di 15 partite complete, caricamento delle successive 15, schede espandibili con caricamento delle colonne avanzate all'apertura. Sigle e legenda, intestazioni accessibili, scorrimento orizzontale effettivo anche su mobile e conteggio giocatori senza tagli. Conservati filtri, ordinamenti e link alla scheda giocatore. La cache di calendario usa fixtures-v2.

Calendario locale: deduplica transitiva per identità API e per data/squadre/competizione. Escluse dalla lettura le vecchie gare SofaScore prive di identità API-Football: avevano date obsolete e generavano doppioni. Le righe storiche con identità API verificata rimangono consultabili. Audit: 297 prossime gare complessive, zero coppie casa/trasferta duplicate in Serie A. Dati originali conservati; nessuna cancellazione dal DB. Anteprima con ora italiana, confronto stagionale e campo a due squadre solo quando le probabili archiviate corrispondono a stagione/avversari/data o identità; visibile l'avviso di dati vecchi. Basic vede soltanto la propria partita autorizzata; le altre anteprime non ricevono formazioni riservate.

Verifiche finali: 809 test Python e 30 subtest passati su 44 moduli (elenco riproducibile in reports/statistics-final-test-modules-2026-11-26.json). Aggiornati cinque test obsoleti: catalogo prezzi Stripe invece del vecchio prezzo inline, fallback dei trasferimenti separato dal provider attivo, query aggregate dei conteggi, caricamento VT90 e percorso esplicito analyze_legacy per la vecchia copertura tattica. Nessuna modifica ai pagamenti o alle regole di selezione per adattare i test. Gli script legacy team_match_service_test.py e web_dashboard_test.py passano. Compilazione dell'intera app con -X pycache_prefix=/tmp/fantagent-pycache (una vecchia cartella collector è di proprietà root), node --check di tutti i JS, tre contratti frontend, pip check, migrazioni e diff check validi. La raccolta indiscriminata pytest è stata interrotta perché importa anche vecchi script eseguibili; non dichiarare verificati tutti gli script legacy.

Browser reale Chromium con identità di test isolate sul servizio locale di verifica, middleware e dati locali effettivi: 30 schede caricate in due pagine senza sovrapposizioni, 22 giocatori nel campo, Basic senza formazioni riservate, tabella mobile scorrevole e nessun overflow documento, zero errori JS e zero richieste esterne. HTTP: anonimo 401, Basic/Premium/admin 200, sospeso 403, data non valida 400. Non è una nuova prova di login Clerk reale. Report reports/statistics-final-verification-2026-11-26.json; screenshot statistics-summary-desktop, statistics-matches-desktop/mobile e statistics-preview-desktop/mobile-2026-11-26.png. Script locale di verifica in data/statistics_final_browser.py, escluso da Git.

Server principale riavviato con il codice corrente: PID 5035, health 200, endpoint privati anonimi 401; pidfile /tmp/fantagent-form-v3.pid e log /tmp/fantagent-clerk-20261123.log. Nessun import o chiamata ai provider, nessuna modifica di credenziali/account/quote. Migrazioni fino a 054 già applicate, nessuna nuova migrazione per questo intervento. Non ripetere i ricalcoli VT90 o le acquisizioni già completate.

Controllo credenziali prima del commit senza esporne i valori. .env, data/ e log restano esclusi; aggiunte esclusioni specifiche dei backup integrali reports/vt90-v1-baseline-*.json e reports/vt90-v31-before-advanced-*.json.gz, conservati localmente perché contengono input amministrativi. AGENTS.md e google.png conservati nel salvataggio. Il riferimento finale del commit è consultabile con git log -1; non salvare chiavi/token nei report.

## Checkpoint precedenti (storico)

# VT90 v4: statistiche avanzate integrate con fallback per blocco — 26 novembre 2026

Ultima autorizzazione utente: «ok va bene facciamo come proponi», dopo analisi delle sovrapposizioni. IMPLEMENTAZIONE E ATTIVAZIONE LOCALI COMPLETATE. Supera il precedente vincolo di sola consultazione delle metriche SofaScore. Base resta 6,0, NON 6,3; rimangono limite Livello3 [-1,5,+2,5], K_min, sterilità, soglie per ruolo, eventi decisivi con clutch, correzioni GRAVE/GRAVISSIMO dopo le attenuazioni e calibrazione esterna (max10% con delta manuale non nullo). Nessuna modifica a IFF, analisi, bonus FVT90 o schema Excel13colonne. Portieri mantengono il motore BASE attuale in questa prima versione.

Nuovo modulo puro app/analysis/vt90_advanced.py: StatisticheSofaScore opzionale (dataclass o mapping), validazione None/bool/NaN/negativi/contatori frazionari. Assente/vuoto/solo fisico/nessun blocco valido => BASE_FALLBACK numericamente identico. Dati parziali sostituiscono solo i blocchi validi; gli altri conservano BASE. Dati già archiviati usati anche quando l'HTTP SofaScore fallisce. Nessuna richiesta HTTP nel calcolo.

Sostituzioni conservative: xGOT+pali al posto dei vecchi punti tiro (cap +0,50 attacco/trequartisti e +0,55 altri); qualità tiro presente anche per chi segna per evitare discontinuità. Spreco progressivo max -0,25, senza duplicare rigore sbagliato, sterilità attiva o episodio GOL_SBAGLIATO_CLAM. Creazione xA+occasioni create al posto dei passaggi chiave, cap+0,65. Distribuzione sostituisce precisione globale combinando la quota osservata nella metà avversaria e piccoli premi cross/lanci, positivi totali cap+0,20. Conduzioni max+0,15; controlli sbagliati oltre1 max-0,12; possessi persi totali restano informativi. Controlli non nuovamente penalizzati in presenza di errore manuale grave. Difesa sostituisce gruppo interventi/intercetti/respinte/spazzate con recuperi e premio ultimo uomo, cap D0,85/M0,65/F0,40; nessun premio ultimo uomo con episodio SALVATAGGIO_MIRACOLO. Duelli aerei separati dal totale della STESSA fonte, non aggiunti al saldo API: aggiunti duelWon/duelLost alla whitelist e riletti i10raw locali (319righe, zeroHTTP). Incompatibilità dei contatori => fallback saldo API.

DatiPartita.statistiche_sofascore aggiunto IN FONDO per compatibilità posizionale; input_data e hash includono il blocco avanzato. Vt90Service.recompute usa lookup locale mappato/deduplicato con policy dalla12ª e soloSerieA. Manual preview/_refresh conserva il nested input e ricalcola con lo stesso motore. Nel breakdown modalita_calcolo, blocchi_usati/fallback, metriche e contributi sostitutivi; vecchie voci segnate sostituito_da e nascoste dalla tabella per non raddoppiare. public_rating elimina anche avanzate.esclusioni per non esporre motivi legati agli episodi admin. UI mostra modalità e blocchi; correzione admin sotto la precisione sostitutiva. Regolamento UI/metadata/Excel aggiornati; versione vt90.js 20261126-advanced-engine-2.

Migrazione054_vt90_advanced_revisions.sql APPLICATA: registra tabella avanzata e policy fra derived_data_revisions con trigger, invalidando voti/cache quando cambiano dati o associazioni. Vecchio server fermato prima della migrazione per non mescolare motori; ricalcolate stagioni2025-2026 (17776presenze) e2026-2027 (11932), totale29708. Ora modello vt90_v4.0:262ADVANCED,29446BASE_FALLBACK, tutte le29446righeBASE conservano identici VT90,calibrato,FVT90,calibrato. 200righeADVANCED cambiano almeno uno dei4voti. Tutte le decisioni manuali conservate. Server locale PID79357, pidfile /tmp/fantagent-form-v3.pid, log /tmp/fantagent-clerk-20261123.log. Nessun deploy/commit/nuovo import esterno/credenziale modificata.

Backup immutabile prima del cambio: reports/vt90-v31-before-advanced-2026-11-26.json.gz (29708righe complete; include dati amministrativi, non pubblicare). Confronto offline /tmp/fa_vt90_shadow.py e reports/vt90-advanced-shadow-2026-11-26.json:29708calcoliBASE identici;319prestazioni avanzate di cui282con voto/37SV. Variazione media/mediana VT90 per ruolo: F -0,0839/0,0; M -0,0958/0,0; D +0,0977/+0,1; GK0/0. Non è una calibrazione empirica definitiva, solo controllo di regressione/distribuzione; pesi euristici versionati.

CDK reale local63/match4521(Atalanta-Inter):2gol,0assist,xG1,1453,xGOT1,7988,xA0,190361, episodioGOL_SBAGLIATO_CLAM GRAVE -0,70 conservato. Prima puro7,2/calibrato7,3, ora7,6/7,7; FVT90 13,6/13,7. Caso sintetico0gol richiesto disponibile in python -m app.analysis.voto_tattica90 insieme a confronto None/ADVANCED, NON confondere con partita reale.

Verifiche:269test preesistenti +20test avanzati passati (289casi complessivi), più20subtest; vt90_advanced_engine_test.py aggiunge20casi su fallback/None/zeri/duplicati/manuali/portieri/privacy. Compilation tutti servizi/analysis/web, nodecheck, displayfrontend, pipcheck e migrazioni ok. Audit DB in transazione con ROLLBACK conferma modificaGRAVISSIMO conserva ADVANCED e peso esterno10%, cambio metriche invalida versione e262risultati persistiti riproducibili. Browser anon401/adminBasicPremium ok, episodi/esclusioni riservatiadmin, tab voti e dettaglioADVANCED, zeroerroriJS e zeroSofaGET; screenshot disponibile. Report: reports/vt90-advanced-activation-2026-11-26.json, vt90-advanced-offline-enrichment-2026-11-26.json, vt90-advanced-post-audit-2026-11-26.json, vt90-advanced-browser-2026-11-26.json, vt90-advanced-engine-admin-2026-11-26.png. Script /tmp/fa_v4_activate.py, /tmp/fa_v4_browser.py, /tmp/fa_v4_post_audit.py; log /tmp/fa_v4_fulltests.log, /tmp/fa_v4_checks.log. Non ripetere import né migrazioni/ricalcoli già completati senza motivo. Ultimo utente «continua da dove ti eri fermato»: proseguire solo eventuali verifiche residue e comunicare completamento con comportamento, zero chiamate SofaScore e esempioCDK.

## Checkpoint precedenti (storico)

# Recupero altre7gare della12ª completato con richieste distanziate — 26 novembre 2026

Utente ha autorizzato esplicitamente le altre7 partite, chiedendo richieste non massive e distanziate. Recupero COMPLETATO: 7GET, soltanto /event/{id}/lineups, nessuna chiamata incidents/stagioni/turni/API-Football, nessun parallelismo o retry. Intervalli casuali50–60secondi fra le richieste, sotto lock PostgreSQL vt90-sofa-import:2026-2027 condiviso con importnormali. Avvio2026-11-26T10:41:23.062860+00:00, fine2026-11-26T10:47:13.491273+00:00. Tutte risposte200, zeroerrori, lockrilasciato e sessione21545conclusa.

Recuperate Lazio-Lecce16285092, Napoli-Torino16285096, Juventus-Venezia16285091, Bologna-Udinese16285090, Sassuolo-Genoa16285094, Milan-Frosinone16285098, Monza-Fiorentina16285093. Prime6×32prestazioni, ultima31:223nuove, tutte abbinate. Con96precedenti: ora 10partite/319prestazioni, tutte319abbinate, zero duplicati localplayer/match. Persistenza solo nella tabella statisticheavanzate; hash di tutte le righeVT90 prima/dopo ciascuna scrittura, in snapshotREPEATABLE READ, conferma nessuna modifica di voti4versioni/input_hash/updated_at/model/data_version. Nessuna modifica alla formula o agli episodi. UI esistente legge automaticamente nuovi dati dopo riapertura scheda/aggiornamento vista; nessun cambio app o riavvio necessario.

Script /tmp/fa_advanced_round12_spaced.py compilato prima dell'esecuzione; rawlocali /tmp/fa-sofa-_event_ID_lineups.json salvati dopo200 per eventuali rilettureoffline. Report dettagliato reports/sofascore-advanced-round12-backfill-2026-11-26.json. Verifica DB+servizio: /tmp/fa_advanced_round12_verify.py e reports/sofascore-advanced-round12-verification-2026-11-26.json. Browser mirato completato con esito positivo, zeroerroriJS e zerorichiesteprovider: /tmp/fa_advanced_round12_browser.py, /tmp/fa-advanced-round12-browser.txt, reports/sofascore-advanced-round12-browser-2026-11-26.json; usaMaignan399/Milan-Frosinone4501 per confermare disponibilità nuova, profilo eposizione sezione, senza chiamateprovider dalbrowser. Non ripetere l'import; tutte7 completate. Nessun commit/deploy, nessun import principale, nessun cambiamento credenziali. Richiesta di recupero dati conclusa e verificata anche nel browser; nessun lavoro richiesto ancora pendente.

## Checkpoint precedenti (storico)

# Recupero autorizzato altre7gare della12ª: in corso, richieste distanziate — 26 novembre 2026

Ultima richiesta utente: acquisire anche le altre7 partite della giornata12, NON massive, distanziate. Supera il precedente vincolo di attesa per le7. Avviato script /tmp/fa_advanced_round12_spaced.py con .venv; sessione exec21545, output nel tool; report progressivo reports/sofascore-advanced-round12-backfill-2026-11-26.json. Scriptcompilato prima, nessun altro import attivo al via. Acquisisce lock PostgreSQL vt90-sofa-import:2026-2027 per tutto il recupero; seleziona solo mancanti tra10fixture già nei cache locali; max7, solo GET/event/{id}/lineups, senza chiamate stagioni/turni/incidents né API-Football. Nessuna richiesta parallela/retry; intervallo casuale50–60secondi fra gli inizi delle richieste, timeout25s; stop al primoerrore. Salva rawJSON in/tmp/fa-sofa-_event_ID_lineups.json per ripresa senza riletture, poi persistedi metriche solo consultazione. SnapshotREPEATABLE READ e hash di tutte le righe VT90 prima/dopo ciascuna persistenza verificano assenza cambiamenti ai voti. Ogni gara in transazione autonoma; giàcompletate restano salvate anche in caso di stop.

Ordine: Lazio-Lecce16285092;Napoli-Torino16285096;Juventus-Venezia16285091;Bologna-Udinese16285090;Sassuolo-Genoa16285094;Milan-Frosinone16285098;Monza-Fiorentina16285093. Prima gara completata32/32, primaHTTP200, nessun cambiamentoVT90. Verificare report/sessione per aggiornamenti; non avviare un secondo recupero mentre il primo è attivo. Comunicare progressi almeno ogni60secondi. Quando finisce: verificare tutte10gare e copertura/duplicati/APIlocale, aggiornare questo checkpoint in completato e rispondere con conteggi, chiamate effettive e voti invariati. Nessun codice app modificato da questa richiesta, nessun riavvio/testunitari generale necessario.

## Checkpoint precedenti (storico)

# Posizione Statistiche avanzate nel dettaglio partita del calciatore — 26 novembre 2026

Richiesta successiva completata: nella scheda del calciatore, dentro il dettaglio della singola partita, Statistiche avanzate ora compare DOPO tutte le statistiche API-Football e subito PRIMA di Come sono calcolati i due VT90. Supera per questo punto il precedente posizionamento subito dopo Impiego e rendimento. Unica sezione espandibile, sempre assente senza dati; nessun cambiamento alle altre viste o alle statistiche stagionali complete. Modificati player_profile.js (matchIndicators) e versione asset index20261126-advanced-2. Nessuna modifica backend/modello/dati/rete o riavvio necessario. Nodecheck e diffcheck passati. Script di verifica browser mirata /tmp/fa_advanced_position_browser.py, report reports/sofascore-advanced-position-browser-2026-11-26.json e screenshot position2026-11-26.png; verificare l'esito del report per il dettaglio del test.

## Checkpoint precedenti (storico)

# Statistiche avanzate solo consultazione implementate su3gare — 26 novembre 2026

Richiesta completata: mostrare le metriche aggiuntive senza modificare VT90. Ultima indicazione utente prevalente: iniziare SOLO con3partite già nei file locali; dire quali, attendere sua decisione per le altre7. Precedenti indicazioni alternate no-storico/solo12 sono superate dal limite finale3. Nessun recupero esterno delle7 avviato. Le3sono Como-Cagliari21.11.26(event16285089), Atalanta-Inter22.11.26(16285088), Parma-Roma21.11.26(16285095). Salvate96prestazioni, tutte96abbinate, ZEROchiamate SofaScore. Report reports/sofascore-advanced-local-import-2026-11-26.json. Hash di tutte le righe VT90 (voti4versioni,input_hash,updated_at,model/data_version) invariato durante import locale, anche alla ripetizione. Nessuna integrazione delle nuove metriche nel modello o nei raw_stats/APIstats; dati separati.

Schema053 APPLICATO: sofascore_player_advanced con PKseason/event/playerSofa, localplayer/matchFK, JSONwhitelistmetriche, minutaggio/posizione/source-date/fetched-time; nessun trigger di revisione per i voti. Policy persistente start_date21.11.2026 derivata dal primo evento della giornata12: impedisce acquisizione/esposizione delle giornate1–11 anche nei normali aggiornamenti. In futuro, quando il normale import legge già lineups per gli episodi, estrae anche queste metriche dalla stessa risposta: unit test conferma sempre due GEToriginali(lineups+incidents), nessuna aggiunta per le metriche. Il cachefactJSON rimane minimo (esclude advanced_players dopo persistenza). I vecchi cachefact senza dettagli non provocano richieste di backfill. Se una vecchia gara della12 viene riletta nel normale import già autorizzato, le metriche si salvano dalla risposta stessa senza chiamate aggiuntive; nessun jobapposito per le7.

Servizio nuovo sofascore_advanced_service.py: whitelist interpretabile (xG,xGOT,xA,chancecreate,distribuzione,cross/lanci/zone,recuperi/perdite/controlli,conduzioni/progressione,duelliaerei,spazzate/ultimouomo,portiere,fisico); indici proprietari/voti esterni e campi con semantica non certificata esclusi. None/NaN/bool/contatori negativi scartati, goalsPrevented negativo conservato, keeper-only perG. Zero osservato resta0. Identità risolte conVt90DraftStore (nomi/iniziali/alias/linkumani), solo partecipanti verificati nella stessa squadra/partita. Orfani conservati e riconciliati quando viene confermata l'identità. Doppie associazioni sullo stesso localplayer/match non sommate: confermata unica preferita, altrimenti escluse. Aggregati sommano soli valori noti, indicano copertura per voce, velocità e miglior conduzione=max; percentuali cross/lanci/uscite basate su campioni con entrambi i contatori osservati, denominatore0 non inventa percentuale.

UI: details Statistiche avanzate immediatamente dopo Impiego e rendimento nel dettaglio partita del profilo; stesse card e gruppi. Anche nelle statistiche stagionali complete si mostra l'aggregato disponibile per squadra/campionato. Se nessun dato, details assente. Nuova colonna finale Statistiche avanzate in API-Football avanzate e aggregate, pulsante Apri dettagli apre modal con fonte e copertura; righe senza dati disabilitate, intera colonna assente se nessuna disponibile. Dati di una fonte non disponibile restano consultabili se già archiviati; le viste non chiamano mai SofaScore. API-Football dettagli rimosso esplicitamente su richiesta perché identico all'aggregato; fallback stato legacy sofa-details→sofa-aggregate. Rimane API-Football aggregate.

Endpoint GET locali /api/football/advanced/availability (batchmax300player, filtri stagione/squadra/competizione) e /api/football/advanced/players/{id} (match opzionale o aggregato). Autenticazione/accountactive e Cache-Control private,no-store; Basic/Premium/admin ammessi come i dati base, anonimo e sospeso401. Nessuna azione provider dai GET. Availability opzionale fallisce senza bloccare le statistiche base, profilo continua senza sezione; lettura dettaglio assente404, indisponibile503. Filtri fonte coerenti: solo SerieA, nessun dato avanzato su amichevoli/altre competizioni o stagione senza dati. Nuovo JSadvanced_statistics condiviso, modal con focus/Escape e richieste annullate su chiusura/cambio, HTMLescaping conservato.

Verifiche:269test+20subtest passati. Nuovo sofascore_advanced_test.py copre dati mancanti/zero/negativi, ruoli, coperture e percentuali/max, cutoff/no-storico, APIactiveplanmatrix, assenza influenzaVT90, numero chiamate importer invariato. Browser reale conadmin/Basic/Premium, profiloTroilo477/4430 sottoImpiego, partita senza dati nascosta, bottone match eaggregato concopertura, squadraTorino senza colonna, solo un tabaggregato, mobile e zeroJSerrors/zero richiesteSofa; reports/sofascore-advanced-browser-2026-11-26.json e screenshot profile/statistics/mobile. CJSfootball_display_frontend_test passato. Python/JScompile,migrazioni,pipcheck,gitdiffcheck passati. Reportverifiche /tmp/fa-advanced-tests.txt e /tmp/fa-advanced-checks.txt. Localimport script /tmp/fa_advanced_local_import.py, browser /tmp/fa_advanced_browser.py.

File nuovi migration053, serviceSofascoreAdvanced, advanced_statistics_routes.py, advanced_statistics.js e test; modificati collectorsofascore_review, vt90_draft_store/import_service, player_profile_service, mainrouter, football_presentation/player_profile/statistics_extensions/index. Server finale riavviato PID72960, pidfile/tmp/fantagent-form-v3.pid/logconsueto. Nessun import principale, nessuna chiamata API-Football/SofaScore per popolare le3, nessun commit/deploy. Workingtree precedente preservato. Lavoro autorizzato concluso; acquisizione dedicata delle altre7 in attesa di esplicita decisione utente, non avviarla autonomamente.

## Checkpoint precedenti (storico)

# Associazioni nomi completate; analisi nuove metriche SofaScore conclusa senza implementazione — 26 novembre 2026

Richiesta associazioni completata: Kieron Bowie/K.Bowie, Alex Jimenez/Jimenez Alejandro, Manga Foe Ondoa/F.Ondoa, Pedro Goncalves/Pote, Ze Pedro/Pedro Jose risolti. Normalizzazione accenti, punteggiatura e trattini Unicode, iniziali con componente completa esatta, tre coppie di soprannomi esplicitamente fornite dall'utente. Unicità richiesta nella stessa squadra/partita e presenza locale documentata, nessun fuzzy o sola somiglianza. Ordine/cognome/nome per Duje Caleta-Car, Matias Moreno, Christos Mandas, Giorgio Cittadini già funzionava. Quattro loro episodi rimasti pending riguardano esito del singolo rigore ambiguo, non identità: id501/582/661/774; ancora da classificare e non applicati.

Approvazione di un nome conferma l'ID Sofa e riusa immediatamente il collegamento sugli altri episodi pending dello stesso giocatore; applica quelli completi come GRAVE e aggiorna i voti restituiti. apply_pending riconcilia prima le candidature anche usando tutte le identità già validate dall'utente. UI mostra nome in archivio, giocatore già abbinato quando manca soltanto il tipo episodio, e motivazione delle statistiche gara incomplete. Recuperati/applicati7episodi senza rete, 654decisioni esistenti preservate. Report reports/vt90-name-matching-applied-2026-11-26.json. Stato snapshot540applicati automatici,121umani,5pending. Sugamele è1509 Sugamele Alessandro (2096merged,4818inactive non toccati): perCagliari-Frosinone4337 mancano i minuti API nelle presenze, perciò non compare fra giocatori impiegati/votabili; ora nota esplicita e campo con nome/minutaggio assente, nessuna presenza inventata o malus su un altro giocatore. Rimane pending276.

Verifiche nomi:256test+20subtest; SQLtest esterno rollback verifica propagazione dopo conferma con fonteIDfittizio, conferma umana e applicazione sorella automatica, zero datiQA residui. reports/vt90-name-matching-db-2026-11-26.json. Browser reale sola lettura:5pending,4già abbinati/rigore da verificare, Sugamele con spiegazione e player required invalido, Bowie precompilato, mobile/JSerror0; reports/vt90-name-matching-browser-2026-11-26.json. Audit573righe ricalcolate coerenti, zero episodi applicati incoerenti; reports/vt90-name-matching-final-audit-2026-11-26.json. Python/JS/migrazioni/dipendenze/diffcheck superati. Nuove modifiche in vt90_draft_store.py, vt90_draft_review_service.py, vt90_drafts.js/vt90_review.js/index e test. Nessuna nuova migrazione. ServerPID70329. Nessun import/rete API-Football/Sofa per questi recuperi, nessun commit/deploy, workingtree precedente preservato.

Domanda successiva API-Football probabili formazioni: documentazione ufficiale consultata https://www.api-football.com/documentation_v3#tag/Fixtures/operation/get-fixtures-lineups . Endpoint per ufficiali (XI/panchina/modulo/allenatore), tipicamente20–40min prima, copertura variabile; nessun endpoint documentato per probabili anticipate. Risposta già data in commentary; Analisi esistente non modificata.

Ultima richiesta attiva: controllare quali statistiche aggiuntive SofaScore si possano recuperare senza aumentare le chiamate, elencare impiego possibile nelle viste e nel VT90 e poi decidere. Utente ha corretto il refuso VT90 e approvato soltanto il controllo. **Nessuna autorizzazione a integrare ancora nuove metriche nel voto/viste/import**. Analisi conclusa su JSON già salvati di3gare/96giocatori effettivi; zero nuove chiamate agli endpoint statistici Sofa. Inventario reports/sofascore-extra-metrics-inventory-2026-11-26.json. Confronto tutti120fixture_detail SerieA correnti,3810righe giocatori impiegati: reports/api-football-player-metrics-inventory-2026-11-26.json. CSV27voci con chiavi, copertura e proposte non implementate: reports/sofascore-extra-metrics-review-2026-11-26.csv.

Osservato nel campione Sofa: xG46/96, xGOT27/96, xA95/96, bigChanceCreated96/96(12positivi), goalsPrevented6/6portieri e anche negativo; ballRecovery,aerialWon/Lost,total/accurateCross,total/accurateLongBalls,totalOwn/OppositionHalfPasses+accurati,dispossessed,unsuccessfulTouch,possessionLostCtrl,lastManTackle,touches,hitWoodwork,totalClearance tutti96/96. Corsa(km,topSpeed,sprint,fasceintensità)87/96; conduzioni93/96, progressione-distanza51/96. highClaims/crossNotClaimed presenti ma sempre0 nel campione: non prometterne reale copertura. ChallengeLost possibile dribbling subito e wonTackle ulteriori contrasti: confermare semantica prima di mappare. Indici proprietari normalized/keeperSaveValue non consigliati nel voto senza metodo trasparente. Spazzate previste inVT90 ma zero valori attuali; dribbling_subiti APIparziale (930/3810 righe raw nonNULL). Errori gravi/chance missed/rigori/salvataggi già coperti dagli episodi: non aggiungere di nuovo gli stessi impatti.

Proposta analitica: priorità gol evitati(portieri, sostituire parte del solo volume parate), creatività con xA+occasioni create condividendo budget conkeypass, recuperi con piccolopeso e tetto, errori di controllo/perdite senza duplicare errori manuali. xG/xGOT, split aerei, cross/lanci, progressioni e fisico prima in sola lettura; evitare premio automatico a km/tocchi/perditeaggregate o xGalto senzaconcretezza. Perduelli/tiri aggregati e sottocategorie usare fonte coerente per gruppo, non sottrarre conteggi di provider diversi. None nonzero, nessun'amplificazione per dati mancanti, pesi da validare (campione piccolo); nessun coefficiente nuovo implementato. Lettura campi dalla stessa risposta lineups non richiede HTTPaggiuntivi nei futuri import. Cache correnti salvano solo episodi: storico senzaJSONcompleto richiederebbe rilettura una tantum, non effettuata.

Fonti primarie consultate: Sofascore compare https://www.sofascore.com/en-us/football/player/compare ; descrizione goalsPrevented rispetto xGOT/golsubiti https://www.sofascore.com/news/antonin-kinskys-rough-17-minute-shift-as-spurs-lose-in-madrid e https://www.sofascore.com/news/world-cup-2026-xg-review-who-created-who-finished-and-which-keepers-saved-the-day ; corsa https://www.sofascore.com/news/premier-league-running-stats-top-runners-from-matchday-1-so-far . Risposta finale all'utente deve presentare elenco e proposta, non procedere alla nuova integrazione finché non la sceglie.

## Checkpoint precedenti (storico)

# Episodi SofaScore automatici e correzione successiva admin — 26 novembre 2026

Richiesta attiva completata: sostituito il flusso obbligatorio bozza/conferma. Gli import applicano direttamente come GRAVE gli episodi con partita/giocatore/codice risolti. Revisione VT90 mostra tutti gli episodi per default, con stato/gravità/impatto e comandi Rimuovi, Porta a GRAVISSIMO/Riporta a GRAVE, Rivedi. Le correzioni ricalcolano VT90/FVT90 puro e calibrato; rimozioni e gravità admin restano valide nei nuovi import. Quelli senza abbinamento o con tipo ambiguo restano visibili da verificare, senza effetto sul voto, come esplicitamente richiesto dall'utente. Il filtro giornata limita soltanto l'elenco. Il pulsante e il post-import automatico acquisiscono tutte le giornate concluse disponibili nell'archivio della stagione selezionata; CLI --round resta possibile per interventi mirati.

Schema052 APPLICATO: origine admin/sofascore negli eventi, autore nullable solo per gli eventi di sistema (nessun admin fittizio), audit con actor NULL per sistema, applied_automatically nelle segnalazioni, cache turni. Eventi automatici non creano collegamenti d'identità dichiarati come confermati da un umano. Applica_pending/approve automatico riusano validazioni partita/squadra/presenza, idempotenza, transazioni e ricalcolo esistenti. Lock stagione acquisito prima del lock bozza per rispettare l'ordine delle revisioni manuali. Modifica/rimozione anche dall'editor ordinario sincronizzano stato/gravità/revisione della segnalazione, impedendo la riapplicazione di episodi rimossi. Cache invalidata dopo commit. API severity/remove protette admin+active, private/no-store; note e dettagli riservati admin invariati.

Import esteso ma con richieste distanziate 2–3.5s, timeout25s, stop al primo errore senza retry aggressivi. Turni e fatti recenti cache30min; turni precedenti cache7giorni. --force rilegge le cache. Applicazione dopo ciascun turno e al termine, anche per la parte acquisita prima di un errore provider. Mancati abbinamenti sono attesi e non rendono fallito l'import. Problemi provider/applicazione registrati senza far fallire l'import calcistico principale. Precedente limite10 partite resta per ogni turno, non per tutta la stagione.

Acquisizione reale avviata via WebJobService in processo CLI separato (non nel registro in memoria del server), log data/web_jobs/758f388689a6.log, report avvio reports/vt90-auto-import-job-2026-11-26.json. Stato finale completed, giornate [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], partite 120, nuovi episodi 558, nuovi applicati 533, errori []. Stato archivio: 533 applicati automaticamente, 107 confermati prima dall'admin, 26 da abbinare/verificare. Questi numeri sono uno snapshot e possono cambiare con l'attività dell'utente.

Verifiche: 239 test e20 subtest passati; sintassi Python/JS, pipcheck, migrazioni e diffcheck. Prova DB transazionale annullata: origine/actor sistema, nessun falso link umano, upgrade/rimozione e ripetizione, conflitti di revisione, sconosciuti lasciati pending; reports/vt90-auto-review-db-2026-11-25.json. Browser admin reale con trasporto delle correzioni intercettato per non alterare episodi reali: editor applicato apre modifica e non duplica, severity/remove, sconosciuti visibili, import senza round anche con filtro2, mobile e nessun errore JS; reports/vt90-auto-review-browser-2026-11-26.json e screenshot admin. Permessi anonimo/Basic/Premium/sospeso verificati nelle route. Audit finale ha ricalcolato e verificato 555 righe interessate dal saldo episodi; zero incoerenze tra eventi attivi e segnalazioni applicate. Report reports/vt90-auto-review-final-audit-2026-11-26.json. Verifica browser finale sui dati reali completati: riepilogo666/533/26, filtro pending con26righe e nessun comando di applicazione automatica per gli irrisolti; reports/vt90-auto-review-final-browser-2026-11-26.json, screenshot completed/unresolved. Nessun errore JS.

File: migration052, models.py, vt90_manual_event_service.py, vt90_draft_review_service.py, vt90_draft_import_service.py, vt90_manual_routes.py, import_vt90_drafts.py/import_with_review.py, vt90_drafts.js/vt90_review.js/index, test automatic_review nuovo e test manuale esteso. Server locale riavviato PID67700, pidfile/log consueti. Nessuna chiamata API-Football, nessun import principale avviato, nessun commit/deploy. Working tree precedente preservato; nessun lavoro richiesto ancora pendente.

## Checkpoint precedenti (storico)

# Dettaglio episodi compatto e giocatore precompilato in Rivedi — 25 novembre 2026

Richieste completate: nel dettaglio VT90, tabella Statistiche individuali, ciascun episodio compare come una sola riga subito dopo Precisione passaggi: scarto dal target, con descrizione leggibile, gravità e impatto con segno. Rimosso il blocco Episodi manuali · solo admin con card, note e lista tecnica duplicate. Visibilità admin invariata; nessuna modifica al calcolo. Helper condiviso VT90UI.breakdown copre anche il dettaglio nel profilo calciatore. Browser reale conferma riga Troilo gravissimo -1,80 nel punto richiesto, nessuna descrizione estesa/note grezze, bonus positivo e escaping, mobile senza overflow. Evidenze reports/vt90-compact-episodes-browser-2026-11-25.json e screenshot omonimo senza browser.

Segnalazione successiva: Rivedi chiedeva di verificare il giocatore. Trovate due varianti nominali non risolte: Sofa Alexsandro Amorim → archivio Amorim (255), Sofa Mikael Ellertsson → Ellertsson Mikael Egill (257), stessa partita4478/squadraGenoa e presenze effettive. Resolver esteso a cognome singolo corrispondente all'ultima parola del nome Sofa e nomi con secondo nome omesso (almeno due componenti coincidenti e inclusione completa dei token); richiede sempre candidato unico nella medesima squadra e partita. Nessuna somiglianza fuzzy, nessun collegamento confermato automaticamente. Aggiornati soltanto i due abbinamenti delle bozze pending con guardia sulla revisione; nessun episodio approvato o voto ricalcolato da questa correzione. Gli import futuri riusano la nuova risoluzione.

loadDraft ora ignora caricamenti precedenti dopo click rapidi su Rivedi. Verifica browser partendo da partita e giocatore vuoti: Amorim, Ellertsson e una bozza già abbinata si precompilano; click rapidi conservano l'ultima scelta, nessun errore JS. Report reports/vt90-draft-autofill-browser-2026-11-25.json, screenshot reports/vt90-draft-autofill-2026-11-25.png. 31 test mirati passati incluse ambiguità/altre squadre/nomi diversi, permessi e batch. Node check, compilazione Python e diff check eseguiti. Modificati vt90.js, vt90_review.js, vt90_draft_store.py, index asset e test resolver. Nessuna migrazione o riavvio necessario: resolver import eseguito dai nuovi subprocess, candidati correnti già aggiornati.

Risposte verificate sul codice, formule invariate: portiere impatto gol0 +.35 se>=60min,1 -.10,2 -.45,3 -.90,4+ -1.40 nel Livello3 (segue Kmin); efficacia parate<60% -.40 e soglie per3/4+gol. Difensore senzaG/A usa soglie attenuate7.6/7.1/6.6/6 per0/1/2/3+gol durante presenza, non malus fisso per rete; conserva25%eccedenza con massimo+.5. Duelli contributo=(vinti-persi)*peso, portiere .02/difensore .08/centrocampista .06/attaccante .04, nel totale Livello3 con limiti/minuti. FVT portiere aggiunge -1 per gol subito. Nessun ulteriore lavoro autorizzato pendente; dati e decisioni dell'utente preservati.

## Checkpoint precedenti (storico)

# Conferma multipla bozze SofaScore completata — 25 novembre 2026

Richiesta utente completata: selezione singola e Seleziona tutti nell'area admin Revisione VT90, con pulsante Conferma selezionate (N). Include solo pending dell'elenco visualizzato con partita, giocatore e codice suggerito definiti; confermate/scartate/ritirate escluse. Chi conferma prima individualmente GRAVISSIMO conserva quell'episodio; la selezione successiva include solo il resto. Gravità proposta visibile in tabella, default GRAVE. Nessuna ulteriore anteprima o finestra di conferma per l'approvazione multipla, come richiesto. Le bozze incomplete richiedono Rivedi. Cambio filtri/ricarica azzera selezione; caricamento rimuove righe precedenti per evitare selezioni obsolete. Checkbox selezione parziale e stato disabilitato durante invio; riepilogo successi/errori, ricarica lista e dettaglio partita/voti.

Backend POST /api/admin/vt90/drafts/approve-selected protetto da ruolo admin e account attivo, private/no-store. Body items [{id, revision}], interi stretti, massimo 500; ID duplicati e lista vuota respinti. approve_many riusa i controlli della conferma singola e aggiorna ciascun episodio/voto in transazione atomica, gestisce separatamente i conflitti senza fermare le altre conferme e invalida la cache una volta per stagione. Ripetizione della richiesta non duplica episodi. Nessuna migrazione aggiuntiva.

Verifiche: 233 test e 20 subtest passati; compilazione Python, node --check e git diff --check. Prova DB reale in transazione annullata: 48 bozze selezionabili, una confermata individualmente GRAVISSIMO, 47 confermate dal batch; prima gravità preservata, ripetizione senza duplicati, rollback verificato. Report reports/vt90-bulk-review-db-2026-11-25.json. Browser reale admin con invio batch intercettato per non approvare dati dell'utente: seleziona tutti, deselezione/indeterminate, filtri, esclusione 2 incomplete, riepilogo parziale, mobile senza overflow/nessun errore JS; report reports/vt90-bulk-review-browser-2026-11-25.json e screenshot reports/vt90-bulk-selection[-mobile]-2026-11-25.png. Test permessi estesi alla nuova route per anonimo, Basic, Premium e sospeso. Durante il lavoro l'utente ha confermato un episodio reale: conservato; non assumere più tabelle manuali vuote come nei checkpoint storici.

File principali: vt90_draft_review_service.py, vt90_manual_routes.py, vt90_drafts.js, vt90_review.js, football_data.css, static/index.html, due test esistenti estesi. Server locale riavviato PID 63698. Nessuna conferma reale eseguita dai test, nessun import principale, commit o deploy; modifiche preesistenti preservate. Tutto il lavoro autorizzato concluso.

## Checkpoint precedenti (storico)

# Revisione VT90 e bozze SofaScore completate — 25 novembre 2026

Stato finale: integrazione autorizzata completata. Il recupero delle segnalazioni SofaScore è automatico dopo gli import calcistici avviati dall'app (WebJobService); applicazione al voto solo dopo conferma admin. Il wrapper app.web.import_with_review conserva l'esito dell'import principale: indisponibilità o errori SofaScore vengono registrati senza far fallire l'aggiornamento principale. Disponibile anche CLI separata .venv/bin/python -m app.web.import_vt90_drafts --season 2026-2027 --round 12.

Revisione VT90, solo admin: lista bozze con Rivedi/Scarta/Riapri, import manuale opzionale, anteprima prima della conferma, GRAVE predefinito modificabile in GRAVISSIMO. Otto codici e sedici pesi richiesti, delta pieno e massimo 10% benchmark se delta non nullo. Modello vt90_v3.1 con base 6.0 già ricalcolato su entrambe le stagioni. Migrazioni 050 e 051 applicate. Note/episodi manuali riservati all'admin anche nelle API; gli altri utenti vedono i voti risultanti.

Acquisizione www.sofascore.com/api/v1 con curl_cffi 0.17.0 (venv e requirements), timeout 25s, attesa 2–3.5s fra richieste, stop senza retry aggressivi su blocchi, cache minima 30 minuti, massimo 10 partite concluse per turno. api.sofascore.com ha restituito 403 nei test; host www funzionante. Identità candidate basate su partita/data/squadra/nome esatto normalizzato, collegamenti confermati dall'admin. Chiavi stabili per occorrenza, reimport senza duplicati né riapertura delle bozze scartate/confermate; cambi della fonte su episodi approvati segnalati senza cancellare il lavoro umano. Campi assenti non equivalgono a zero. Rigori ambigui e grandi occasioni richiedono verifica.

Import corrente: giornata 12, 10 partite, 51 bozze. Reimport e pulsante browser verificati: ancora 51, nessun duplicato. Nessun episodio applicato: manual events e audit ancora 0 dopo rollback dei test. Troilo rilevato con errorLeadToAGoal, lasciato in bozza. Anteprima base6: puro/calibrato 7.5/7.0; ERR_MOVIMENTO_GOL GRAVE 6.4/6.4, GRAVISSIMO 5.7/5.8. Non attribuire automaticamente una gravità maggiore né dichiarare tutti i bigChanceMissed equivalenti a gol clamorosi divorati.

Verifiche finali: 230 test e 20 subtest passati; Python/JavaScript, dipendenze e migrazioni verificati. Test DB transazionali annullati: approvazione atomica e idempotente con ricalcolo, conflitti di revisione, reimport, conservazione delle decisioni umane. Browser reale admin/Basic/Premium, desktop/mobile, nessun errore JS; utenti non admin senza editor e API 403, sessioni sospese verificate nei test. Evidenze reports/vt90-sofa-draft-db-2026-11-25.json, reports/vt90-sofa-drafts-browser-2026-11-25.json e screenshot reports/vt90-sofa-drafts-admin-2026-11-25.png. Log verifiche /tmp/fa-sofa-draft-regression-tests.txt e /tmp/fa-sofa-draft-checks.txt.

Server locale riavviato PID 63014 (pidfile /tmp/fantagent-form-v3.pid; log /tmp/fantagent-clerk-20261123.log). Nessun import principale avviato per i test, nessun consumo API-Football aggiuntivo, nessun commit/deploy. Working tree preesistente preservato. Nessun passo autorizzato ancora pendente.

## Checkpoint precedenti (storico)

# Manuale/base6 completati; import bozze SofaScore autorizzato e in lavorazione — 25 novembre 2026

Richieste attive da completare: integrare il test SofaScore riuscito nell’area admin come BOZZE GRAVE da approvare, e agganciarlo agli aggiornamenti quando vengono lanciati gli import. Utente ha approvato “se funziona implementalo pure” e poi aggancio aggiornamenti. Nessuna conferma ulteriore necessaria. Non attivare automaticamente malus Sofa: solo proposte e approvazione umana.

Già completato: vt90_v3.1, BASE6.0 richiesta utente (sostituisce6.3). app/analysis/vt90_manual_events.py con8codici e16pesi esatti GRAVE/GRAVISSIMO. Delta pieno dopo attenuazioni/ruolo/Kmin, clamp3–10 dopo somma, max10%benchmark se Delta!=0, trace delta_manuale/eventi_manuali/dettaglio_voto. CRUD admin vt90_manual_event_service.py e vt90_manual_routes.py, migration050 APPLICATA, ORM EventoManualeGiocatore. API /api/admin/vt90/manual-events/catalogue, matches?season&round, matches/{id}, manual-events/preview, POSTmanual-events, PATCH/DELETE{id}. DefaultGRAVE, noimpatto arbitrario, requestUUIDidempotente, optimisticrevision, softdelete/audit autore, solo partite concluse e giocatori impiegati. Episodi e voti aggiornati atomici, lock perseason, guardieconcorrenza/sorgenti. Preview prima conferma, avviso somma ai malus automatici.

UI pronta vt90_review.js, voce solo-admin Revisione VT90, giornata/partita/giocatore/episodio, radioGRAVE/GRAVISSIMO, note(minuto/riferimento libero), anteprima4voti, conferma, modifica/rimozione, storico. Solo accountReady admin crea editor. public_rating rimuove note/eventi/input_hash da normale dettaglio e inputs ratings; nonadmin vede solo voti aggiornati. API controlla ruolo+statusactive, private/no-store. Basic/Premium editorassente+403.223test+20subtest passati;80test mirati dopo base6 passati. DBtest realeCRUD in transazione esterna ANNULLATA: ripristino esatto, idempotenza, conflitti/audit e sopravvivenza a recompute. Nessunepisodio reale inserito: tabellemanual/audit COUNT0. Browser3ruoli desktop/mobile passato. Troilo477/4430,ParmaRoma21.11,BASE6: puro7.5/cal7.0; GRAVE→6.4/6.4;GRAVISSIMO→5.7/5.8. Browser noteXSS solo anteprima non salvata. Reports vt90-manual-db/browser/calculation-audit/snapshots-2026-11-25.json. Ricalcolati11932+17776input due stagioni. Server PID56856,/tmp/fantagent-form-v3.pid,/tmp/fantagent-clerk-20261123.log. Nessunimportprincipale attivo, nessuncommit/deploy.

Cache: _version esclude vt90_manual_events per vt90-ratings e analysis. Vt90Service.version usa vt90-ratings. lookup/records cachekey include revisionmanuale, data_version righe esclude manuale(non invalida stagioni). Recompute carica load_events e controlla revisione sotto lockseason(no overwriteconcorrente). Form/deals invalidati revisiontrigger e warmup; IFF/Analisi invariati. main/index include nuove route/script e allowedview vt90-review. Moduli nuovi e modifiche noncommittati, workingtree preesistente enorme preservato.

Test Sofa riuscito: api.sofascore.com→403 requestsheaders e curl_cffi. **www.sofascore.com/api/v1→200** turno,lineups,incidents. Season26/27 id95836 da seasons,round12. Campione Parma-ASRoma16285095,Atalanta-Inter16285088,Como-Cagliari16285089.96giocatori impiegati;5campicritici presenti.14segnalazioni/16occorrenze(due bigChanceMissed2). TroiloSofa1516324 errorLeadToAGoal1;Carboni errorLeadToAShot1;Elphege bigChanceMissed2. Zappacosta/Bastoni penaltyConceded1;incidents duePKsegnati,unoper squadra. Non identifica esplicitamente autorefallo: codiceGOL candidato perunicità PKavversario, sempre da confermare. Nessun clearanceOffLine positivo nelcampione. bigChanceMissed non garantisceclamoroso: bozze, nonmalusautomatici. Assente nonèzero. Nonripristinare vecchiocollectorSofa eliminato: solo proposte critiche.

Scriptisolati /tmp/fa_sofa_probe.py(requests403),fa_sofa_probe_curl.py(api403),fa_sofa_direct_probe.py(wwwlineups200),fa_sofa_probe_www.py(7HTTP200,delay2–3.5fraogniGET),fa_sofa_draft_preview.py(DBreadonlymapping). curl_cffi0.17.0 SOLOin /tmp/fa-sofa-probe-deps, ancora NONrequirements/venv. Grezzi /tmp/fa-sofa-_event_16285095_lineups.json eanaloghi,incidents e /tmp/fa-sofa-_unique-tournament_23_season_95836_events_round_12.json. Output reports/sofascore-www-feasibility-2026-11-25.json e sofascore-draft-preview-2026-11-25.json:14bozzeGRAVE,tutte14candidate match+nomeesatto+team/data unici,zeroDBwrites. Troilo4430/477.14segnalazioninon16episodi: creare peroccorrenza conchiavestabile. Campi errorLeadToAGoal,errorLeadToAShot,bigChanceMissed,penaltyConceded,clearanceOffLine. Campo G identificaGK,altroERR_MOVIMENTO.

Da implementare: migration051 bozze/import-run/cacheminima/linkidentita; client wwwcurl_cffi con timeout/delay/stop403,no retryaggressivi; mapping fixturedata/homeaway e rosa partita realmenteimpiegata, nomesortednormalizzato solo candidato, tabellalinkconfermata,nessunfuzzyauto. UIadmin import/giornata, lista bozze approva/scarta, approvazioneManualEvent atomica/idempotente+voti; importsolo bozze noninfluisce. Reimport nonduplica/nonripristina scartate/confermate. Duebigchance→2bozze. Rigori ambigui codiceverificare,non esitoaltrorigore. Aggancio automatico come fase accessoria NONbloccante dopo importapp, logerrorisuccesso.

Aggancio studiato: WebJobService._spawn/start conoscono kind update-all/update-team/update-api-football/full/refresh eupdate/full/resume/retry-league. Preferire wrapper app.web.import_with_review(eseguecomandooriginale, poi bozzenuova ultima giornataconclusa della stagione). Conservare exitcode principale,403Sofa nonfalliscetutto. Wrapper _spawn solo importfootball(nonbozzestesso);groupcancel conchild stessoPG. UIimportbozze può nuovo metodo WebJobService -m app.web.import_vt90_drafts e polling /api/jobs/{id} esistente(admin). update_all chiama import_api_football_full.py duevolte; wrapperesterno unavolta fineflusso evita20fetchpersquadra. Noneseguire veroaggiornamentocompleto pertest: mockhook eimportSofa separato.

Tool: PowerShellcwd nonaffidabile, usarewsl.exe -dUbuntu --cd /home/antonellofederico/projects/FantAgent o PTY19041(bashcwdcorretto,echooff). PTY96611 pager/terminalecorrotto,CtrlC inviato,evitare. Ogni write_stdin<6000caratteri oppure rejected. SeexecScriptRunning usarefunctions.wait. WSLE_ACCESS_DENIED→retryrequire_escalated(prefixwslapprovato). Nonspawnareagents. AppsonoWslrepo, tanti dirtyfileprecedenti dapreservare. Nessungoalcreato.

## Checkpoint precedenti (storico)

# Campo giornata visibile solo nella vista per turno — 25 novembre 2026

In Voti Tattica90, Statistiche stagionali nasconde il campo Giornata, la scelta della versione Excel e il pulsante Excel. Il CSV segue la stagione e i filtri, senza giornata o versione nascoste nella richiesta. Voti della giornata ripristina i controlli e conserva il turno precedentemente scelto. Testo di aiuto coerente con la vista; guardia sul download Excel anche per invocazioni programmatiche. Modificati solo vt90.js e il suo asset index (v=20261125-vt90-3); nessuna modifica al modello, ai dati o al backend, nessun riavvio necessario.

Verifiche: node --check e git diff --check; browser autenticato Premium con stato iniziale, cambio vista, filtro giornata3, ritorno stagionale senza round, download CSV506righe, ripristino giornata3, mobile senza overflow e nessun errore JS. Evidenze reports/vt90-season-controls-2026-11-25.json e screenshot vt90-season-controls / vt90-round-controls-2026-11-25.png.

## Checkpoint precedenti (storico)

# VT90 v2 applicato e verificato — 25 novembre 2026

Richiesta utente autorizzata: quattro regole di correzione insieme alle considerazioni concordate. Modello finale **vt90_v2.0.2**. Base6,30, S.V./eventi/clutch/FVT90 conservati. VT90 puro rimane indipendente dai voti esterni; solo il calibrato usa il disaccordo esterno. Nessuna nuova fonte o abbonamento, nessuna chiamata API-Football: ricalcolo dei dati locali. Nessuna modifica a IFF, titolarità/Analisi, auth o pagamenti.

Portieri: parate .45*sqrt(parate); save_pct<.60 comporta -.40 quando calcolabile; golsubiti0 +.35 se>=60min,1 -.10,2 -.45,3 -.90,4+ -1.40. Queste voci sono nel livello campo e seguono Kmin. Tetti6,5 con3reti e6 con4+, aumentati soltanto di .5 se rigore parato documentato. Eccezione rigori parati ignota: non inventarezero; motivazione nel breakdown. Attacco e trequartisti documentati: se0gol/assist/rigoriprocurati, tiroinporta nongol .06 ealtritiri -.04;>=60min e>=4tiri riduce SOLO somma contributipositivi al60%, malus intatti. Tetti7,3/7,5 se>=3keypasses. Trequartista inferito solo da griglia API completa/univoca e modulo della stessa partita, non dal nome o da una stagione futura.

Difensori senzaG/A: soglie7,6/7,1/6,6/6 per0/1/2/3+gol subiti durante presenza. Centrocampisti senzaG/A:7,6 o6,8 se3+golincampo. Come concordato, queste soglie sono ATTENUATE: oltre soglia mantiene25%dell'eccesso, massimo soglia+.5. Limiti effettivi rispettati anche dal calibrato. Un assist o gol esclude queste soglie. Nuovi malus moderati: rigore causato-.50, dribblingfallito-.04 quando i contatori sono noti/coerenti. Nessuna amplificazione delle metriche rimaste quando altre sono ignote: fattore ridistribuzione1, copertura soltanto diagnostica.

Calibrazione dinamica: riferimento esterno60%API/40%Diretta, oppure unico voto disponibile. Peso esterno20% fino a scarto .8; crescita lineare fino45% a scarto1,2. Non usa minimo indiscriminato, non dichiara di aver riconosciuto un errore grave. Pure immutato dai benchmark. Nuovi file app/analysis/vt90_rules.py e app/services/vt90_participation.py; modulo principale voto_tattica90.py, contesto/adapter/metadata/export/JS spiegazione aggiornati. Nessuna migrazione aggiuntiva (campi nuovi in JSON esistente049). Form/cache modello form_v7_2_iff_vt90_columns; key snapshot forma incorpora anche versioneVT90 per evitare colonne obsolete. JS vt90.js queryv=20261125-vt90-2.

Gol subiti in campo: cronologia con ingresso/uscita/espulsione, recuperi eautogol, score riconciliato; dato ignoto seconfini mancanti o goal coincide col timestamp sostituzione/rosso. Mai usare tutto il risultato per chièuscito. Zero rigori procurati dedotto soltanto da tabellino concluso, eventi presenti/lista, score riconciliato, nessun rigore assegnato alla squadra e nessuna contraddizione nei contatori individuali. Rigori parati0 deducibile analogamente senza rigori avversari; metadati spiegano provenienza. AltrimentiNone restaNone e le condizioni non dimostrabili non si applicano.

Ricalcolati29.708input: 2026-2027 11.932righe/4.812voti;2025-2026 17.776righe/10.657voti (due precedentiSV ora conevento decisivo rigorecausato). Audit verifica ogni puro/calibrato/FVT90, limiti, pesi<=45%, noamplificazione. SerieA corrente medie prima→dopo: portieri7,282→6,662;difensori7,231→6,656;centrocampisti7,227→6,881;attaccanti7,066→6,783. Voti>=8 difensori262→35,portieri75→2. Sono risultati descrittivi della taratura euristica, non validazione indipendente della qualità sportiva. Ancora3portieri con gol subiti ignoti e23conteggi rigori parati ignoti nell'intero archivio valutato; disponibilità/avvisi espliciti.

Caso confermato Troilo Mariano477/Parma-Roma4430del21.11: assist1 verificato in statistiche edeventi. Puro8,1→7,8;calibrato7,8→7,2;FVT90nuovi8,8/8,2. Golincampo5 confermati, ma soglia senzaG/A non applicabile perchéassist. Calibrato55%algoritmo+27%API6,25+18%Diretta6,4. Errore sul gol riferito dall'utente non presente come evento individuale, non attribuito automaticamente.

Verifiche concluse:203test+20subtest,79test cache/form/warmup dopo aggancio modello, compilazionePython/JS,pipcheck/migrazioni,football_display_frontend_test.cjs, gitdiffcheck. Browser realeClerkPremium verifica entrambiExcel423codici eCSV471righe, profilo/statisticheTroilo, dettaglio calcolo base-only nel profilo, spiegazione nuova calibrazione, dueportieri4+gol rispettano6anchecalibrato, forma, campettiAnalisi11+11, desktop/mobile senzaoverflow/JSerrors. Evidenze reports/vt90-v2-audit-2026-11-25.json,vt90-v2-snapshots-2026-11-25.json,vt90-v2-browser-2026-11-25.json, screenshotvt90-v2-*.png,exportv2-Voti_*.xlsx/.csv, esempi vt90-v2-examples-2026-11-25.txt. Baseline precedente immutabile reports/vt90-v1-baseline-2026-11-25.json.

Server locale aggiornato e riavviato PID52042, pidfile/tmp/fantagent-form-v3.pid,log/tmp/fantagent-clerk-20261123.log. Nessun import in corso, nessun commit/deploy. Workingtree precedente conservato. Nessun passo della richiesta VT90v2 ancora pendente.

## Checkpoint precedenti (storico)

# VT90 e FVT90 completati — 25 novembre 2026

Stato attivo: implementazione e verifica concluse. Sono disponibili entrambe le versioni richieste: **VT90 puro** (solo statistiche/eventi individuali) e **VT90 calibrato** (80% algoritmo, fino al 20% API-Football/Diretta). FVT90 e FVT90 calibrato aggiungono bonus/malus solo nella nuova vista **Voti Tattica90**, immediatamente dopo Fantacalcio.it, con nomi cliccabili alla stessa scheda comune. La voce esistente Fantacalcio.it non è stata rinominata; proposta futura: “Listone e quotazioni”, mantenendo l'attribuzione della fonte.

Export richiesto anche senza un import automatico verificato: Excel .xlsx con primo foglio Fantacalcio, quattro righe metadati, blocchi squadra e 13 colonne Cod., Ruolo, Nome, Voto, Gf, Gs, Rp, Rs, Rf, Au, Amm, Esp, Ass. Selettore puro/calibrato determina Voto; foglio Tattica90 conserva entrambe le versioni e i FVT90. Nessun ID locale inventato come codice listone: giocatori non associati nel foglio separato. CSV UTF-8/BOM con separatore punto e virgola, tutti i risultati dei filtri, non solo la pagina. Regolamento +3 gol azione/+2,5 gol rigore, conteggi separati Gf/Rf; FVT90 non limitato a 10. Dati ignoti restano vuoti/ND, zero solo se documentato. File ufficiale corrente protetto (401), schema verificato sui lettori primari pubblici: non promettere compatibilità con futuri importer ancora inesistenti/non verificati.

Modello **vt90_v1.0.1** in app/analysis/voto_tattica90.py; esempi eseguibili con .venv/bin/python -m app.analysis.voto_tattica90 e risultato reports/vt90-examples-2026-11-25.txt. Pesi euristici trasparenti, non validati empiricamente. Redistribuzione delle metriche mancanti con copertura esplicita, limite campo [-1,5,+2,5], Kmin solo campo, base6,30, contesto clutch solo per eventi cronologici riconciliati; nessun bonus vittoria/sconfitta. Espulsioni dirette distinte da doppia ammonizione. Portiere: riduzione per rigore subito solo se attribuibile al portiere titolare per l'intera partita; distanza dei tiri non disponibile. Nessun voto quando minutaggio/ruolo/dati fondamentali mancano. FVT90 non calcolato se manca un contatore fanta necessario.

Migrazione **049_vt90_ratings.sql applicata**; openpyxl3.1.5 ed et_xmlfile2.0.0 in requirements/venv. Nuovo namespace vt90-ratings preparato per primo nel warmup; guardie versione modello e revisione sorgenti, senza autoinvalidazione. Ricalcolo offline concluso su due stagioni: 2026-2027 11.932 righe/4.812 voti/4.697 FVT90; 2025-2026 17.776 righe/10.655 voti/FVT90. Fonte DB locale, nessuna chiamata API-Football. Snapshot forma e affari aggiornati; matematica IFF, algoritmi Analisi e quote/pagamenti/auth invariati. Cache forma form_v7_1_iff_vt90_columns. Int HTTP page_size corregge la conversione query e valida 30/40.

Verifiche: 177 test passati +20 subtest (algoritmo, contesti, export, auth Basic/Premium/admin/sospeso, profilo, statistiche batch, forma, warmup, cache e route), node sintassi e football_display_frontend_test.cjs passati, compilazione servizi/analisi/route, pip check e migrazioni senza errori. Audit riproduce tutti i 29.708 input archiviati, confronta voto puro/calibrato/FVT90, bounds e pesi esterni <=20%. Browser Clerk Premium: vista/filtri, entrambi i file Excel reali, CSV oltre40righe, profilo con4voti, statistiche, forma, desktop/mobile senza overflow o errori JS e campetti Analisi11+11. Giornata12:471righe,281voti,423codici listone,48nonassociati; De Ketelaere63=VT90 8,4/cal8,4/FVT90 14,4, API8,45/Diretta9,1.

Evidenze: reports/vt90-snapshots-2026-11-25.json, vt90-data-audit-2026-11-25.json, vt90-browser-2026-11-25.json e screenshot vt90-*.png; Excel reali Voti_Tattica90_Stagione_2026-27_Giornata_12.xlsx e Voti_Tattica90_calibrato_Stagione_2026-27_Giornata_12.xlsx. Server locale riavviato a codice stabile, PID48797, pidfile /tmp/fantagent-form-v3.pid, log /tmp/fantagent-clerk-20261123.log. Nessun import in corso, nessun commit o deploy. Working tree preesistente preservato. Restano separati gli ID Diretta/API non riconciliati documentati nel precedente checkpoint; non inventare associazioni per riempire voti.

Verifica aggiuntiva conclusa: spiegazione del calcolo nel profilo (solo voti base, senza FVT90) e colonne in entrambi i tab API-Football aggregate/dettagli, report reports/vt90-profile-audit-browser-2026-11-25.json. Per futuri sviluppi: validazione empirica per ruolo/copertura; xG/xA individuali ed errori che portano a tiri/gol sarebbero utili solo con una fonte individuale disponibile, senza attribuire gli xG di squadra ai singoli.

## Checkpoint precedenti (storico, istruzioni operative superate dai risultati sopra)

# VT90 / FVT90 in lavorazione — 25 novembre 2026

Nuova richiesta attiva: voto statistico Tattica90 in tutte le viste con voti, nuova voce sotto Fantacalcio.it con VT90/FVT90 e download Excel nello schema del file voti, CSV completo. L'utente ha confermato **mostrare entrambe le versioni**, pura e calibrata, per decidere dopo; FVT90 e FVT90 calibrato solo nella vista dedicata. Ha accettato che l'import automatico su Leghe non sia disponibile/verificato, ma vuole mantenere lo standard del file. Regolamento FVT90 conserva scelta precedente +3 gol azione /+2,5 rigore.

Creato modulo puro app/analysis/voto_tattica90.py: dataclass italiane, base6.3, eventi/clutch richiesti, matrice ruolo, None espliciti e redistribuzione proporzionale dei coefficienti mancanti sulle metriche disponibili, bounds livello3, Kmin solo campo, S.V., pure e calibrazione separati. 20 test puri passati in vt90_algorithm_test.py. main include tre profili richiesti. Modello euristico vt90_v1.0, non dichiarare validazione empirica. Quando ogni metrica ed evento sono sconosciuti non inventa6.3: ritorna voto non disponibile. I tiri in porta sottraggono i gol già valutati. Se i contatori fanta necessari mancano, FVT90 resta ND: non sono trasformati in zero.

Migrazione 049_vt90_ratings.sql applicata; tabella derivata separata, inputhash/datataversion/modelversion/input e breakdown perappearance, nessun trigger di revisione sulle scritture derivate. Servizi nuovi vt90_service/context/view/export e route /api/vt90 in vt90_routes.py registrate in main. Prime elaborazioni2026-2027 (11932 presenze/4812 voti) e2025-2026 (17776/10655) completate. Sono appena stati aggiunti contesti portieri da rigore documentato per l'intera partita: rieseguire preparazione finale dopo ulteriori correzioni. Fonte tutti dati DB, nessuna API-Football chiamata.

Integrazione colonne backend già aggiunta ad ApiFootballStatsService list/batch/aggregate, MatchQuery/TeamMatch, PlayerSummary, PlayerProfile summary/partite/season datasets, FormSnapshot (solo colonne, matematica IFF invariata), FootballDisplay roster e FootballData player_season, FantacalcioService.latest/current metrics, V13.pool (decorazione solo output con medie stagione/storico). Form model/cache ora form_v7_1_iff_vt90_columns; Analisi/criteri ottimizzatore invariati. Warmup vt90-ratings è il primo job e nuovo CORE namespace, manca verifica completa del namespace/metadata. I test warmup prima fallivano8conteggi per nuovojob; aspettative incrementate di1 ed elenco atteso include VT90, ma rerun ancora da fare.

Frontend già aggiunto vt90.js con nav Voti Tattica90, filtri/stagione/giornata, due VT+dueFVT, esportazione, dettaglio spiegabile; script caricato ultimo in index. Colonne alle statistiche3tab+riepilogo+presenze/dettaglio partita, profile4voti+grafico4serie+lazybreakdown, roster,player-form,FCstats/offerte,FCsquad/storico; alcuni dettagli di copertura UI e sintassi ancora da verificare. Vecchia voce Fantacalcio.it NON rinominata (solo proposto “Listone e quotazioni”). Schema XLSX: sheet Fantacalcio,4righe metadati,blocchi squadra+header13col Cod.,Ruolo,Nome,Voto,Gf,Gs,Rp,Rs,Rf,Au,Amm,Esp,Ass; Gf escludePK,Rf contaPK. Secondo foglioTattica90 con entrambe le versioni/FVT; non associati in foglio a parte, mai usare ID interno comeCod ufficiale. openpyxl3.1.5/et_xmlfile2.0.0 installati e aggiunti a requirements.

Verifiche ancora da fare: nuovi test contesto eventi/SV/missing/bonus/fixture transfer/separazione extra source/persistenza/export roundtrip e protezioni Basic/Premium/admin; rerun regressioni mirate; validareallUI e exportreali. Correggere bug se emergono, aggiornare versioni query asset di tutti i file modificati, preparare snapshotVT90/forma a codice stabile, riavviare server esistente verificandoPID36072/cwd (nessun import è attivo), browserClerk e screenshot. Non dichiarare finito. Script preparo /tmp/fa_prepare_vt90.py e log /tmp/fa-vt90-preparation.txt; testlog /tmp/fa-vt90-backend-tests.txt. Working tree molto sporco preesistente da conservare; nessun commit/deploy.

Ricerca primaria ufficiale: guida Leghe https://leghe.fantacalcio.it/guide-leghe-fantacalcio/gestione-lega/impostazione-delle-opzioni-calcolo-79 descrive3fonti, nessun import file verificato. Download ufficiale https://www.fantacalcio.it/api/v1/Excel/votes/21/12 risponde401 (non tentare aggiramenti). Struttura13col osservata nel lettore XLSX dell'autore https://github.com/sasadangelo/fantacalcio/blob/main/fantacalcio_scores_processor.py; blocchi squadre a partire dariga5 in https://github.com/riccardopiola/fantacalcio-downloader/blob/master/src/convert.js (versione2023con12col, usare13col2024conRs). Non promettere compatibilità con qualunque futuro importer. Termini ufficiali marchio https://www.fantacalcio.it/termini-e-condizioni consultati: rinominare un menu non equivale a una licenza dati, nessuna conclusione legale definitiva.

## Checkpoint precedenti (storico)

# Recupero Diretta completato — verifica 25 novembre 2026

Autorizzazione utente “continua” eseguita. Job ff0c554b7ba2, avviato 24/11 18:41:30, terminato 2026-11-24T19:31:51, returncode 0. Raccolta incrementale nuova senza resume, 20/20 squadre completate, nessuna parziale o fallita. Non avviare ulteriori import per questa stessa richiesta: il recupero richiesto è terminato e verificato.

Risultati DB: +1.027 presenze Diretta, da 13.986 a 15.013; +449 voti Diretta, da 4.610 a 5.059. Riepilogo del job: 1.027 righe inserite e 6.138 aggiornate, 39 risultati-squadra con copertura mancante riaperti (non 39 partite uniche). Tutte le dieci gare Serie A del turno 21–23 novembre hanno ora voti; viste API delle 20 squadre restituiscono complessivamente 278 voti Diretta associati alle presenze dell'ultimo turno. Esempio verificato nei servizi e nel browser autenticato Premium: De Ketelaere 22.11.26 API 8,45 (tabella arrotondata 8,5) e Diretta 9,1, entrambi visibili in Statistiche > API-Football avanzate e nella scheda partita. Nessun errore JavaScript. Account admin usato solo per avviare il job nel registro dell'app; monitor e controllo Premium usciti dai rispettivi account test permanenti.

Evidenze: reports/diretta-recovery-2026-11-24.json ora phase=verified; baseline/finale diretta-recovery-before/after-2026-11-24.json; audit dei collegamenti diretta-recovery-verification-2026-11-25.json; report browser diretta-recovery-browser-2026-11-25.json; screenshot diretta-recovered-statistics e diretta-recovered-profile-2026-11-25.png. Log import data/web_jobs/ff0c554b7ba2.log. Processo import concluso, nessun riavvio del server o deploy necessario. Nessun nuovo consumo API-Football, modifica pagamenti/auth o algoritmo IFF.

**Limite residuo separato dal download:** 41 presenze API del turno senza voto Diretta associato, di cui 14 da almeno 15 minuti. Per diversi casi il voto è scaricato ma il giocatore ha ID locali distinti tra API e Diretta (esempi Éderson 804/64, Skorupski 759/87, Vitinha 1208/270, Bremer 1248/309). Altri giocatori hanno avuto solo pochi minuti: non assumere che ogni ND sia un errore o abbia un voto alla fonte. Elenco completo in reports/diretta-recovery-identity-review-2026-11-25.json. Non effettuate nuove fusioni o attribuzioni basate su nomi simili. Eventuale riconciliazione di queste identità è un intervento successivo distinto; non dichiarare che ogni voto di ogni presenza sia ormai collegato.

Codice della correzione già validato nel checkpoint precedente con 22 test mirati +20 subtest e vecchio test incrementale. In questo recupero nessuna ulteriore modifica al codice applicativo; validazione sui dati reali e HTTP/browser. Working tree preesistente preservato, nessun commit.

## Checkpoint precedenti (storico)

# Recupero voti Diretta in corso — 24 novembre 2026

L'utente ha autorizzato il recupero con “continua”. Avviato tramite endpoint amministrativo dell'app, account test admin permanente, job ff0c554b7ba2, PID 39452, 18:41:30 locale. Comando: collect-league Serie A --full --incremental --season 2026-2027 --retries 2 --delay 0.5 --team-delay 1.0. Nessun --resume, limiti squadra/profili assenti. NON avviare una seconda raccolta concorrente. Server PID 36072 resta acceso perché contiene il registro dei job; non riavviarlo durante il recupero.

Monitor autenticato tramite Clerk in /tmp/fa_diretta_recovery.py, eseguito nella sessione PTY 19041; log /tmp/fa-diretta-recovery.txt. Aggiorna ogni 15s reports/diretta-recovery-2026-11-24.json con fase, stato, avanzamento e righe salvate. Log import vero data/web_jobs/ff0c554b7ba2.log, checkpoint data/league_checkpoints/serie-a-2026-2027.json. Il monitor si disconnette dall'account alla fine. Confronto pre-import in reports/diretta-recovery-before-2026-11-24.json: 13.986 presenze Diretta, 4.610 rating, 8 gare dell'ultimo turno senza alcuna presenza; Como–Cagliari e Napoli–Torino avevano voti solo per una delle squadre. helper /tmp/fa_diretta_coverage.py consente verifica post-import. API-Football non chiamato.

Da completare: attendere tutte le 20 squadre, gestire errori reali senza dichiarare successo dal solo checkpoint, controllare voti per entrambe le squadre delle dieci gare e in particolare De Ketelaere 22.11.26 (fonte live 9,1), API statistiche/profilo, frontend con entrambi i voti, persistenza e snapshot successivi. Non dire ancora che tutti i voti sono stati recuperati. Diagnosi e correzione nello storico sottostante.

## Checkpoint precedenti (storico)

# Aggiornamento 24 novembre 2026 — diagnosi e correzione raccolta Diretta incrementale

L'utente ha chiesto perché l'ultimo import non abbia scaricato i voti Diretta e se avesse sbagliato l'import. Confermato: nessun errore dell'utente. Due percorsi distinti: Aggiorna tutto / Aggiorna squadra restano volutamente solo API-Football, come deciso nella migrazione precedente; raccolta Diretta manuale separata. Il job Diretta 61380df5c8dd del 24/11 18:24:30–18:31:57 è stato avviato correttamente e riporta 20 squadre completate, ma 18 senza profili letti, 1.376 profili saltati in totale (78 Atalanta). La verifica incrementale usava esclusivamente l'esistenza di Match diretta completed nel calendario come prova di raccolta: falso quando la fixture era stata salvata senza presenze/voti.

Riproduzione sulla fonte reale, senza salvare voti: risultato Atalanta–Inter 22.11.26 jkjRvZXb presente nel calendario, zero rating Diretta; gli altri 12 risultati recenti Atalanta hanno voti. Il profilo live De Ketelaere restituisce 9,1 proprio per quella partita, quindi non si tratta di un voto assente presso Diretta. Evidenze in reports/diretta-incremental-audit-2026-11-24.json; log originale conservato e checkpoint dell'utente non alterato.

Corretto CollectService: per saltare un risultato servono voti effettivi Diretta di giocatori della rosa, con identità canoniche/alias; il risultato da solo, voti API, voti dell'avversaria, panchine zero o rating nulli non bastano. Le gare senza voti riaprono la lettura dei profili e la finestra può arretrare fino al primo buco nei risultati recenti. Il cursore per giocatore usa solo presenze Diretta, evitando che una data API successiva nasconda voti Diretta precedenti; eventuale --from-date esplicito continua a essere rispettato. Il controllo verifica presenza di voti della squadra, non certifica che ogni singolo voto della partita sia coperto.

Aggiunto contatore matches_missing_ratings e messaggio Recupero voti Diretta al log; LeagueCollectService ora propaga realmente le righe inserite/aggiornate e le fixture, prima stampate come zero per omissione nel riepilogo. Corretto anche il testo per righe nuove di partite già nel calendario. Il file league_collect_service.py appartiene a root: due modifiche mirate eseguite con WSL root tramite comando escalato autorizzato; proprietà preservate.

Verifica: 22 test mirati +20 subtest passati, vecchio incremental_collection_test.py valido; compilazione Python, migrazioni senza pendenti, git diff --check. Test includono orchestrazione completa con sorgenti miste, alias, avversari, panchine, voto assente, recupero dopo salvataggio, cursore fonte e data esplicita, log e conteggi. Test API ordinario solo API-Football confermato invariato.

**Stato recupero:** è stata eseguita solo una lettura live del singolo profilo, nessun nuovo import completo né salvataggio del voto 9,1. La raccolta dell'utente era già in esecuzione con il codice vecchio ed è terminata prima della correzione. Per recuperare i voti saltati occorre una nuova raccolta Diretta incrementale normale (Diretta · manuale / update-league), senza Riprendi: il vecchio checkpoint segna già tutte le squadre completed. Nessuna necessità di import stagionale completo, nuovi token API o riavvio server; il prossimo subprocess userà i file corretti. Non dichiarare i voti già recuperati. Nessuna modifica ai pagamenti, autenticazione, IFF o fonte primaria.

## Checkpoint precedenti (storico)

# Aggiornamento 24 novembre 2026 — visibilità voto Diretta

L'utente non vedeva Voto Diretta in Statistiche > API-Football avanzate e nel dettaglio della singola partita del profilo. Verificato nel browser: il campo era già previsto nelle due viste, ma per Atalanta–Inter 22.11.26 il dato Diretta manca in archivio e compariva come trattino. I voti sono presenti per altre gare: Carnesecchi, Monza–Atalanta 08.11.26, API 9,11 e Diretta 8,4, verificato su entrambe le viste. Nessuna attribuzione del voto di un'altra partita o sostituzione tra fornitori.

Modifiche frontend: colonne dei due voti portate subito dopo il nome nei tre tab API-Football; celle Diretta mancanti esplicite “Non disponibile”. Stessa indicazione e nota nel gruppo Impiego e rendimento delle statistiche partita. Riepilogo di ogni gara nel profilo mostra entrambi i voti con fonte etichettata; archivio Diretta continua a etichettare il proprio voto correttamente. Eliminata duplicazione della colonna Minuti negli aggregati. Versioni dei quattro asset aggiornate; ricaricare la pagina per le schede già aperte. Area riservata al pulsante chiusura per evitare sovrapposizione ai voti.

Verifica: 64 test mirati Python +20 subtest, contratto frontend con casi Diretta presente/assente/zero, node --check su tre file JS, migrazioni senza pendenti, git diff --check. Browser Clerk Premium reale: colonne in evidenza, valore 8,4 nella stessa gara in tabella e profilo, caso dato assente, aggregati/dettagli, mobile senza overflow e nessun errore JS. Evidenze reports/diretta-visibility-browser-2026-11-24.json e screenshot diretta-*.png. Backend, IFF, calendari, dati e pagamenti non modificati; nessun import o deploy.

## Checkpoint precedenti (storico)

# Aggiornamento 24 novembre 2026 — Indice di Forma Fantacalcio (IFF)

Richiesta Forma calciatori completata e integrata nell'app locale. Regolamento confermato dall'utente con “la seconda”: +3 gol su azione, +2,5 gol su rigore; il rigore segnato è un sottoinsieme dei gol totali. Altri bonus/malus: assist +1, rigore parato +3, ammonizione −0,5, espulsione −1, rigore sbagliato −3, autogol −2, gol subito −1 solo portieri. Un fantavoto già presente per la singola gara ha precedenza, anche se zero; altrimenti si ricostruisce dal voto API-Football e dai bonus/malus locali. Non si usa la fantamedia stagionale come voto della partita, né si presenta il risultato API calcolato come voto ufficiale Fantacalcio.it.

Matematica pura, documentata e indipendente dal DB in app/analysis/fantacalcio_form.py, con dataclass e regole configurabili. Finestre consecutive N contro N (3/5/8 ecc.), senza ribilanciamento artificiale della prima finestra quando la stagione è corta. M sui G incontri giocati; G=0 dà M=0. F=1 fino a un'assenza, altrimenti G/(N−1), con N=1 protetto. P=M×F; Delta=P recente−P precedente. Striscia +0,35 quando gol o assist in almeno ceil(N/2) partite di calendario: più bonus nella stessa partita contano una volta. IFF=P recente+0,40×Delta+striscia; assenza totale recente forza IFF=0. Ordinamento principale IFF, stati TOP IN FIRE / IN ASCESA / IN CALO / STABILE con soglie richieste. Trend crescita/calo ora coerenti con soglie ±0,8; TOP può avere trend stabile. Senza periodo precedente il Delta è assente, IFF provvisorio usa solo P recente+striscia.

App: nuove colonne IFF, P recente, Delta, presenze, bonus striscia, media FV, fattore presenza e P precedente; filtro Stato IFF oltre ai filtri esistenti. Rendimento stagionale ordina per IFF 5vs5 di Serie A e mostra separatamente la fantamedia dell'intera stagione. Nessuna soglia minima di minuti esclude artificialmente i subentranti. Voto mancante in una presenza non è zero o assenza: l'indice esatto resta non valutabile. Anche gare di calendario senza statistiche individuali importate restano esplicitamente sconosciute. Bonus/malus non documentati non sono fatti passare per zeri accertati: etichetta FV calcolato parziale e campi mancanti nella risposta. Nel 3vs3 corrente 29 giocatori hanno almeno un contatore incompleto tra le due finestre; indice calcolato sui contributi disponibili con avviso. Non promettere copertura completa su finestre lunghe: audit 8vs8 con 447 indici valutabili su 602, 30vs30 nessuno per i buchi nell'archivio delle gare più vecchie. Correggere questa copertura richiederebbe dati aggiuntivi, non voti inventati.

Adapter fonti in fantasy_fixture_service.py e fantacalcio_form_adapter.py: ID canonici, rigori/autogol/cartellini dagli eventi locali, deduplicazione tra fixture_detail e fixture_event, confronto per stessa partita, copertura nota delle risposte vuote distinta da risposta mancante. Nuovi snapshot solo Forma con FORM_MODEL_VERSION=form_v7_iff_fantavoto. Snapshot delle altre viste conservati. Vecchio punteggio 0–100 conservato come legacy_performance_score esclusivamente per non cambiare la scala dell'ottimizzatore rosa. Entrambi i campetti Analisi restano presenti e indipendenti.

Verifica: 169 test mirati passati e 20 subtest, compilazione Python servizi/route/modulo/demo valida, node --check player_form.js valido, controllo migrazioni senza pendenti e git diff --check valido. Browser reale Clerk Premium: ordinamento numerico, formula, filtro TOP, finestre 3/5/8, stagionale, Maignan valutabile (IFF 7,4484, F=1), mobile senza overflow, due campetti con 11 giocatori ciascuno, zero errori JavaScript. Restrizioni Basic <=7 verificate nell'integrazione dei filtri; nessuna quota prova consumata.

Evidenze: reports/iff-data-audit-2026-11-24.json, reports/iff-browser-2026-11-24.json e screenshot iff-recent / iff-season / iff-mobile-2026-11-24.png. Esempio completo eseguibile: .venv/bin/python iff_demo.py; sorpresa IFF 9,93, bomber continuo 9,63, mediano in ripresa 6,62. Test in fantacalcio_form_test.py. Nel recente 3vs3: 602 giocatori, 123 in crescita +131 in calo +342 stabili +6 senza confronto; tutti hanno IFF, 33 TOP IN FIRE. Stagionale: 591 giocatori, 587 indici valutabili e 4 con voti mancanti.

Server locale aggiornato su http://127.0.0.1:8000/app, PID /tmp/fantagent-form-v3.pid (36072 al controllo), log /tmp/fantagent-clerk-20261123.log. Nessuna migrazione nuova, chiamata API-Football, modifica dati originari, account, pagamenti, commit o deploy. Prossimo passo: valutazione utente della nuova classifica IFF; poi attività già segnate nello storico.

## Checkpoint precedenti (storico)

# Aggiornamento 24 novembre 2026 — ripristino secondo campetto Analisi

L’utente ha chiesto perché mancasse il secondo campo del modello recente. Era stato rimosso durante l’unificazione del modello 55/45; ora entrambi i campetti sono presenti e vengono calcolati separatamente. Primo: gerarchie 55% e breve 45%, formula precedente conservata. Secondo: ultime min(4,G) gare convocabili, titolarità 65% e minuti 35%, con prior/warm-up iniziale, rientro fisico e penalità sostituto d’emergenza condivisi. La qualifica del titolare rientrante per il controllo emergenza resta basata sulle gerarchie del modello combinato. In entrambi i casi SciPy assegna 11 slot, testa gli ultimi 5 moduli, applica compatibilità 1/.85/.1 e continuità 1.02. Gli undici possono coincidere; l’interfaccia lo dice, senza costruire differenze artificiali.

Motore aggiornato ad api_lineup_v2_incremental_two_views; recent_lineup non è più una copia di lineup. Chiavi snapshot Analisi versionate separatamente tramite ANALYSIS_MODEL_VERSION: gli snapshot Forma non vengono invalidati da questo ripristino. Preparate entrambe le formazioni per le 20 squadre: tutte con 11 disponibili e identità uniche; su Sassuolo cambia anche il modulo (3-4-3 combinato, 4-3-3 recente). UI mostra etichette dei due modelli, pesi recenti 65/35, punteggi propri, differenze tra gli undici e rende cliccabili tutti i calciatori.

57 test mirati su motore, cache e integrazione API passati, con quattro nuovi casi per prior/rientri recenti, differenza effettiva di selezione e invalidazione della sola cache Analisi. Compilazione Python e node --check validi. Audit in reports/analysis-two-pitches-data-2026-11-24.json; report browser e screenshot analysis-recent-pitch*.png. Server locale aggiornato sul consueto http://127.0.0.1:8000/app. Nessuna migrazione, import provider o modifica account/pagamenti.

## Checkpoint precedenti (storico)

# Aggiornamento 24 novembre 2026 — correzioni statistiche e nuovi algoritmi

Richiesta successiva dell’utente completata. Gaetano e Raspadori erano duplicati, non giocatori da eliminare: confermato esplicitamente dall’utente. Rimossi dalla scheda partita il blocco “Dettaglio tecnico esistente · anteprima” (rimozione ora autorizzata) e dal tab Statistiche i pulsanti Altre Fonti / Altre Fonti aggregate. Archivio originario conservato nel database e in Dati completi.

Rosa API-Football usata come identità canonica in endpoint squadra, riepilogo, statistiche avanzate e Analisi. Risolti gli alias attraverso player_merges e ID API, senza cancellare o unire ulteriori righe del DB. Atalanta: 33 giocatori nella rosa e una sola voce ciascuno per Gaetano/Raspadori; Touré è filtrato sotto Parma. Tre tab API-Football condividono le colonne, con coppie riusciti/tentati dove utili, voti API e Diretta separati, e campi interamente assenti nascosti. Eliminato il vecchio gruppo Dettagli avanzati con colonne SofaScore vuote. Aggregati: presenze/voti contano le partite giocate, non la panchina.

**Convenzione passaggi aggiornata su esplicita istruzione utente:** passes.accuracy API-Football indica il numero di passaggi precisi nel progetto. Errati = totali − precisi, percentuale = precisi / totali; se denominatore zero la percentuale è assente e conteggi contraddittori non producono valori negativi. Vale anche per le righe già importate, calcolato in lettura dai dati originali; collector aggiornato per gli import futuri. Questo sostituisce la precedente scelta di lasciare l’unità ambigua. Aggiunto rientro/fine periodo agli infortuni solo se un episodio datato dello stesso giocatore copre quella segnalazione. Cartellini gialli e rossi resi come rettangoli CSS di colore esplicito, con etichette accessibili. Nei trasferimenti i record Free agent con il nome della persona come club diventano Svincolato; filtrati falsi cambi squadra verso lo stesso ID.

Forma recente e stagionale: media dei punteggi delle sole gare giocate nella finestra di calendario, fattore F=1 con zero o una assenza, altrimenti G/(N−1), P=M×F, zero quando G=0, delta tra finestre consecutive disgiunte. Conservata la normalizzazione dei componenti per ruolo, resa comune ai due periodi e ottimizzata con bisect. Rimosse le soglie che impedivano il confronto per una singola assenza/poco impiego; disponibilità futura distinta dal rendimento storico. Aggiunti tab Stabili e Senza confronto e conteggi server dopo restrizione del piano. Ultimo controllo recente predefinito: 602 calciatori = 202 in crescita + 248 in calo + 152 stabili. Stagionale Serie A: 591 calciatori; Maignan valutabile, fattore presenza 1.0. Campioni di inizio stagione adattivi e senza sovrapposizioni; finestra recente predefinita 3, confronto stagionale 5 contro 5.

Nuova Analisi con dataclass pure in app/analysis/api_lineup_optimizer.py e adapter API in app/services/api_team_analysis_service.py. Ruoli specifici ricavati da modulo e griglia API-Football, secondari dalle osservazioni; posizione generica di rosa come ripiego se manca lo storico. Ultimi 5 moduli, assegnazione globale scipy.optimize.linear_sum_assignment. Coefficienti esatti primario 1.0, secondario 0.85, incompatibile 0.1; bonus moltiplicativo 1.02 all’ultimo modulo. Disponibilità filtrata prima dell’ottimizzazione. Storico convocabile esclude solo infortuni/squalifiche: scelta tecnica, riposo e inattività non sono infortuni. Gerarchie 55% e breve 45% con sotto-pesi richiesti, prior 50 e transizione prime 4 convocabili, rientro medico ≥3 gare ×0.85, sostituto d’emergenza ×0.75 solo con prova su stesse partite e titolare nuovamente disponibile. Uno storico assente al nuovo acquisto usa il prior, senza aggiungere panchine prima delle prime evidenze nella squadra. UI con un solo undici del modello combinato e punteggi /100. Il vecchio motore dei servizi separati di Probabili formazioni non è stato globalmente sostituito: la richiesta riguardava Analisi.

Dipendenze aggiunte nella .venv e requirements.txt: scipy 1.18.1, numpy 2.5.5. Nessuna migrazione. Snapshot invalidati per versione algorithms_v6_1_calendar_presence_scipy_rosters e ricalcolati localmente; niente chiamate API-Football o nuovi import. Verifica: 138 test Python mirati passati, 20 subtest, contratto frontend passato, compilazione Python, sei controlli node --check, pip check e git diff --check validi. Audit di tutte le 20 squadre su unicità, appartenenza e 11 assegnati disponibili. Browser Clerk reale Premium: tre tab statistiche, alias, cartellino giallo RGB verificato, blocco tecnico assente, somme trend, Maignan, Analisi con rosa 33 e 11 titolari, mobile senza overflow, nessun errore JS/HTTP. Test account permanenti e Basic conservati; nessun consumo delle prove Basic.

Evidenze: reports/football-revision-data-2026-11-24.json, football-revision-snapshots-2026-11-24.json, football-revision-browser-2026-11-24.json e screenshot revision-*.png. Inventario DB rigenerato con la nuova convenzione passaggi. Server locale aggiornato su http://127.0.0.1:8000/app, PID /tmp/fantagent-form-v3.pid, log /tmp/fantagent-clerk-20261123.log. Nessun commit/deploy o modifica dei pagamenti/autenticazione.

## Checkpoint precedenti (storico)

# Aggiornamento 24 novembre 2026 — database, squadre e scheda calciatore

Richiesta attuata sul database locale, senza chiamate/import API-Football e senza modificare Clerk, Stripe, ruoli o quote. Inventario riproducibile con `.venv/bin/python database_inventory.py`: 52 tabelle, 55 FK fisiche, 4 viste SQL, 82.479 dataset API-Football in 24 categorie, 1.143 percorsi JSONB censiti su tutte le righe, 113 squadre locali. Report HTML/JSON e schema Mermaid in `reports/database-inventory-2026-11-24.*` / `reports/database-relations-2026-11-24.mmd`; nessun contenuto di righe personali esportato, solo schema e conteggi delle tabelle account.

Il tab Squadre resta limitato alle 20 partecipanti Serie A della stagione selezionata. Titolo squadra apre il dettaglio stagionale completo; riquadri Rosa / Partite / Infortuni aprono le rispettive viste. Rosa da snapshot API con data raccolta e nomi cliccabili nella scheda comune. Partite disputate filtrabili per competizione, statistiche della sola squadra selezionata e primo/secondo tempo se archiviati. Infortuni: segnalazioni ultima gara distinte dallo storico stagionale, senza presentarle come diagnosi attuale. Nuovo menu Stagione in corso: classifica, marcatori, assist, gol+assist, gialli, espulsioni (rosso diretto+doppio giallo), minuti. Graduatorie dai player_season Serie A completi locali; unione dei periodi in squadre diverse senza duplicare il giocatore, campi incompleti non trattati come zero.

Scheda calciatore: conservati i 10 indicatori partita e aggiunte sezioni con tutti gli altri campi disponibili, percentuale tiri nello specchio, cartellini accanto ai bonus, titolo Voto API-Football. Maglia posteriore SVG simulata con numero da rosa e nome, colori da formazione o palette illustrativa dichiarata. Statistiche stagionali in riquadri; carriere, trasferimenti, indisponibilità e vittorie del palmarès in righe; Fantacalcio in riga; quotazioni solo prima rilevazione e variazioni; archivio Diretta più leggibile. Nascosti Fixture Event e Stagioni disponibili, conservato il selettore stagione.

**Richiesta utente ancora da rispettare alla prossima modifica:** il vecchio albero tecnico partita da Match Id NON è stato eliminato. Resta chiuso in “Dettaglio tecnico esistente · anteprima” finché l’utente non valuta la nuova versione. Nessuna ulteriore rimozione automatica.

Limiti verificati: `passes.accuracy` senza unità resta dato API, non diventa arbitrariamente passaggi completati o percentuale. Percentuale precisione solo con conteggi espliciti oppure valore già con %. `tackles.blocks` indica tiri respinti, non spazzate; clearances mancanti restano —. Quotazioni/import non contengono una giornata: si mostra la data, senza stimare la giornata. Snapshot rosa/allenatori non provano una rosa storica. Dati non esposti in viste dedicate: cronaca completa eventi, formazioni complete, previsioni provider e confronti; restano in Dati completi.

Verifica: 42 test Python mirati passati; contratto frontend passato; compilazione Python, cinque controlli node --check, controllo migrazioni e git diff --check validi. HTTP nuovi endpoint: anonimo 401; Basic, Premium e admin 200; sessione sospesa 403 nel test middleware. Browser Clerk reale Basic: 20 squadre, rosa 34 giocatori, scheda popolata, maglia, 7 sezioni statistiche, dettaglio tecnico conservato, statistiche squadra, infortuni, 20 righe classifica, tutte le graduatorie, cambio 2025/2026 e ritorno. Desktop 1440 e mobile 390 senza overflow o errori JS. Account test permanenti conservati e Basic senza consumi delle prove. Evidenze in `reports/football-display-browser-2026-11-24.json`, screenshot delle nuove viste.

Un vecchio test billing `basic_policy_metrics_test.py::test_inline_checkout_uses_admin_price_and_revision` fallisce anche fuori dal nuovo codice: il mock precedente non gestisce il controllo account Stripe aggiunto nei lavori precedenti. Non modificato il billing per questo intervento; eseguiti gli altri 42 test con `-k 'not inline_checkout'`. Non dichiarare l’intera suite del repository verde.

Server locale aggiornato su http://127.0.0.1:8000/app; PID `/tmp/fantagent-form-v3.pid`, log `/tmp/fantagent-clerk-20261123.log`. Nessun deploy o pagamento reale. Prossimo passo: l’utente può provare Squadre e Stagione in corso e valutare se eliminare il blocco tecnico originale. Poi riprendere le attività calcistiche/produzione già annotate nello storico.

## Checkpoint precedenti (storico)

# Aggiornamento 23 novembre 2026 — login personalizzata e account test permanenti

Su richiesta dell’utente il modulo Clerk e stato allineato alla grafica Tattica 90: testo blu scuro, primario verde lime, accenti ciano, bordi arrotondati, spazi e caratteri coerenti con la precedente login. Stili applicati tramite Appearance ufficiale, con pulsanti social a larghezza intera; traduzione italiana ufficiale `@clerk/localizations` 4.26.3 inclusa localmente con licenza MIT. Moduli accesso/registrazione verificati a 1365 e 390 pixel, colori effettivi controllati e nessun overflow o errore JavaScript. Evidenze: reports/clerk-login-theme-2026-11-23.json e relativi screenshot.

Creati tre account di sviluppo riutilizzabili, da conservare per le prove manuali:

| Profilo | Username Clerk | ID locale | Password nel `.env` |
| --- | --- | ---: | --- |
| Basic | test_basic | 82 | TEST_BASIC_PASSWORD |
| Premium | test_premium | 83 | TEST_PREMIUM_PASSWORD |
| Admin test | test_admin | 84 | TEST_ADMIN_PASSWORD |

Sono account nuovi distinti dai precedenti profili legacy e dall’admin personale ID 3. Accesso con username/password, ruolo effettivo e logout verificati nel browser per tutti e tre; il Basic ha prove per account e quota giornaliera ancora intatte. I normali account e i loro dati sono conservati. Le password generate sono soltanto nel `.env` riservato e non compaiono nei report. I tre account sono riservati all’istanza Clerk di sviluppo e non vanno migrati automaticamente in produzione.

Evidenze: reports/manual-role-test-accounts-2026-11-23.json, con identificativi e nomi delle variabili, senza password. Non eliminare questi tre utenti durante future pulizie QA: sono stati richiesti esplicitamente per l’uso manuale. Rimane attivo Clerk su http://127.0.0.1:8000/?login=1. La fatturazione resta Stripe test; nessun deploy o pagamento reale.

## Checkpoint precedenti (storico)

# Aggiornamento 23 novembre 2026 — Clerk attivo in sviluppo

Chiavi Clerk di sviluppo salvate dall’utente e verificate con Backend API e frontend reali. La variabile pubblica copiata dal modello Next.js e stata riportata anche nel nome `CLERK_PUBLISHABLE_KEY` usato dal progetto. Provider attivo: `AUTH_PROVIDER=clerk`; origine locale http://127.0.0.1:8000, configurata anche come `AUTH_PUBLIC_URL` e `CLERK_AUTHORIZED_PARTIES`. Chiavi e dettagli privati restano esclusivamente nella configurazione locale.

Su esplicita indicazione dell’utente e stata associata l’email reale richiesta all’admin esistente (ID 3), creato il suo account nell’istanza Clerk di sviluppo e collegata l’identita. ID locale, ruolo, piano, nome e preferenze conservati; nessuna rosa spostata o cancellata. Nessuna password trasferita a Clerk. Backup privato del collegamento in `/tmp/fantagent-clerk-admin-link-backup.json`.

Sessioni Clerk reali collaudate con utente temporaneo: login/logout nel browser, Basic/Premium/admin/sospeso dal server, accesso anonimo negato e checkout Stripe test annuale con importo server 14,35 euro. Modulo Clerk reale verificato a 1365 e 390 pixel senza errori JavaScript o overflow; corretti gli stili globali che interferivano con i componenti. Google e Facebook raggiungono le rispettive pagine OAuth; Apple e disponibile nel modulo. **Il primo accesso sociale con l’account personale dell’utente non e stato effettuato dall’agente.**

160 test Python passati con Clerk attivo nella configurazione locale, quattro gruppi di controlli frontend passati. Test legacy isolati dal provider attivo per evitare dipendenze dalle chiavi reali. Rimosso l’utente QA da Clerk e DB, eliminato il cliente Stripe test, scaduto il checkout e fermato il server isolato 8001. Rimane una sola identita Clerk locale: l’admin richiesto. Stripe resta in modalita test; nessun deploy o pagamento reale.

Passo utente: aprire http://127.0.0.1:8000/?login=1 e usare Google con l’email indicata per l’admin. Il precedente cookie locale non autentica in modalita Clerk; la password locale non e stata copiata nel provider. Per produzione serviranno istanza/chiavi Clerk e OAuth proprie dei provider, con collegamenti utenti verificati.

Evidenze correnti: [attivazione Clerk](reports/clerk-activation-2026-11-23.json), screenshot indicati nel JSON. Log server `/tmp/fantagent-clerk-20261123.log`, PID `/tmp/fantagent-form-v3.pid`. Dati calcistici non aggiornati da questa lavorazione; dopo la prova personale riprendere aggiornamento incrementale e verifiche identita/Analisi annotate in RIPRESA_LAVORI.md.

## Checkpoint precedenti (storico)

# Aggiornamento 23 novembre 2026 — autenticazione Clerk predisposta

Richiesta utente: dare priorita al cambio autenticazione e consentire registrazione/accesso con Google, Facebook e altri provider abilitati in Clerk. Integrazione predisposta con SDK Python ufficiale 7.1.1 e ClerkJS 6 su frontend vanilla. **Il provider attivo resta `local`: manca il collegamento a un’app Clerk con le sue chiavi. Nessun login social reale e stato ancora collaudato.**

Migrazione 048 applicata: identita esterne collegate agli ID utente esistenti e tentativi di collegamento limitati; password nullable per i nuovi account social, hash esistenti conservati. I nuovi utenti Clerk diventano Basic; ruoli, sospensioni, proprieta e fatturazione Stripe restano nel DB. Email verificate dal backend Clerk. Una corrispondenza email non unisce automaticamente account: serve confermare la precedente password. Token verificati per firma RSA, issuer, origine autorizzata, scadenza e sessione attiva. I cookie legacy non autenticano in modalita Clerk e i vecchi endpoint password sono disattivati in tale modalita.

160 test Python passati e quattro gruppi di controlli frontend passati. Login/logout locale verificati nel browser a 1365 e 390 pixel, senza errori JS o overflow; account QA rimosso. Query dei callback escluse dai log HTTP del comando web. Migrazione, sintassi Python/JS, dipendenze e diff check validi. Test JWT usano firme reali con chiavi effimere; il contratto frontend Clerk usa uno stub e non dimostra il funzionamento OAuth remoto.

## Primo passo alla ripresa: collegare Clerk

1. Creare o scegliere un’app di sviluppo nel [dashboard Clerk](https://dashboard.clerk.com), abilitando email, Google e Facebook. In sviluppo i due provider possono usare le credenziali condivise Clerk.
2. Dalla pagina API Keys salvare `CLERK_PUBLISHABLE_KEY` e `CLERK_SECRET_KEY` nel `.env` locale, senza copiarle in chat o nei report. Le chiavi Stripe restano nelle variabili `STRIPE_*`.
3. Verificare il collegamento dell’account admin esistente prima del cambio. Il collegamento self-service richiede la stessa email verificata e la password locale precedente; account con email fittizie o diverse richiedono una migrazione controllata, senza assegnare privilegi dal profilo social.
4. Configurare `AUTH_PROVIDER=clerk` e `CLERK_AUTHORIZED_PARTIES=http://127.0.0.1:8000` (oppure l’origine realmente usata), poi riavviare il server e collaudare social login, logout, account esistenti e Stripe. `AUTH_PUBLIC_URL` puo definire l’origine per l’auth; in assenza si usa `BILLING_PUBLIC_URL`. `AUTH_SECRET` resta configurato. `CLERK_JWT_KEY` e opzionale: in assenza l’SDK recupera le chiavi pubbliche Clerk.
5. In produzione predisporre istanza/chiavi Clerk di produzione e credenziali OAuth proprie Google/Meta, origine HTTPS e collegamenti utenti verificati. Attivazione email e recupero password saranno gestiti da Clerk quando il nuovo provider sara attivo.

Evidenze: [autenticazione](reports/clerk-auth-verification-2026-11-23.json), [browser locale](reports/clerk-local-browser-2026-11-23.json). Server locale attivo; log `/tmp/fantagent-clerk-20261123.log`, PID nel file consueto. Stripe resta configurato soltanto in test. Nessun commit, deploy, import di utenti su Clerk o modifica delle credenziali esistenti.

## Checkpoint precedenti (storico)

# Aggiornamento verificato — 23 novembre 2026: Stripe test

Ripreso e completato il flusso abbonamenti locale. Mensile 2,99 euro, semestrale 12,56 euro (-30%), annuale 14,35 euro (-60%): checkout ospitato e rinnovi verificati per tutte le durate. Webhook firmato attiva Premium dopo fattura pagata; errore di rinnovo revoca, recupero pagamento ripristina. Disdetta a fine periodo e cancellazione immediata verificate. Portale clienti test configurato.

Corretto l’adattamento delle risposte SDK, aggiornati i test, vincolati prezzi e accessi all’ambiente/account. Vecchi checkout chiusi al cambio durata/prezzo; richieste concorrenti riusano la sessione; riabbonamento dopo cancellazione consentito. Nessuna nuova migrazione: 046/047 erano gia applicate.

124 test passati, compilazione Python e quattro controlli JavaScript validi. HTTP reale anonimo/Basic/Premium/admin/sospeso, origine, importi server, concorrenza; browser desktop/mobile senza errori JS o overflow. Rimossi 11 account QA e tre clock Stripe con i loro clienti/abbonamenti test. Zero clienti billing nel DB locale dopo la pulizia; account e rose utente conservati.

Server locale e listener Stripe attivi. Pagina http://127.0.0.1:8000/premium. Riavvio listener: `.venv/bin/python stripe_test_listener.py`. Configurazione solo test in `.env`, nessuna chiave nei report. Pagamenti reali e pubblicazione restano da predisporre.

Evidenze e screenshot: [collaudo](reports/billing-verification-2026-11-23.json). Prezzi e avvio: [PRICING.md](PRICING.md). Nessun commit o deploy eseguito.

## Checkpoint precedenti (storico)

> **Prezzi aggiornati il 18 novembre 2026:** 2,99 euro/mese già impostati; proposta semestrale -30% (12,56 euro) e annuale -60% (14,35 euro), ancora da implementare. Riferimento corrente: [PRICING.md](PRICING.md). I prezzi negli altri report sono storici.

> **Ripresa salvata il 18 novembre 2026:** leggere prima [RIPRESA_LAVORI.md](RIPRESA_LAVORI.md), con checkpoint, prossimi passi e proposte ancora da approvare.

# Aggiornamento verificato — 17 novembre 2026, sera

Riferimento corrente: [rilascio Basic, statistiche e probabili](reports/basic-metrics-lineups-release-2026-11-17.md).

- Probabili recuperate: 10 gare del calendario corrente, 20 undici; fonti della stessa partita soltanto, colonne mancanti con trattino. Corretti lettori SOS Fanta/Gazzetta/Fantacalcio.it e il pulsante Aggiorna fonti. Gli articoli vecchi non vengono riutilizzati come pubblicazioni aggiornate.
- Analisi usa l'ultimo modulo documentato e confronta separatamente le probabili aggiornate. Inter 3-5-2: dieci nomi ammissibili e secondo posto in attacco esplicitamente da confermare. [Audit e proposte ancora da approvare](reports/analysis-review-2026-11-17.md).
- Basic: una creazione, un salvataggio di nuova rosa, una valutazione, un consiglio condiviso per account; modifiche/applicazione proposte alla rosa salvata consentite. Premium/admin illimitati. Prezzo iniziale 8,99 euro/mese e otto soglie modificabili dall'admin in Impostazioni. Stripe resta non configurato.
- Migrazioni 044/045 applicate. Ammissibilità Serie A verificata dalle 20 rose correnti API, con flag reversibili e storico conservato. Di Gregorio/Oyono J esclusi dalle nuove rose.
- Identità riconciliate con backup/alias: fra i casi Spence, Anguissa, Nico Paz e Mendy. Mendy Paul/P. Mendy/Paul Mendy ora condividono ID 144 e API 626704; un’unica riga Mendy nel riepilogo Cagliari. Profili incompleti non vengono fusi soltanto per iniziale/cognome; verifica delle presenze aggiunta, conflitti lasciati alla revisione.
- Metriche individuali/aggregate più esplicite: passaggi, dribbling, duelli e falli; Forma v5 e pool rose v4.4 usano i dati osservati. Null distinti da zero.
- Ultima suite mirata: 359 test + 30 subtest passati; compilazione Python e sette JavaScript validi. Browser Basic: limiti/applicazione proposte e confronto piani verificati; admin: refresh fonti, trattini, crosscheck e otto soglie verificati. Controlli 401/403/200 corretti; account QA temporanei rimossi.
- Server locale riavviato; 31 snapshot finali pronti dopo la riconciliazione Mendy, documentati nel report JSON. Nessun deploy o commit eseguito. AGENTS.md e google.png preesistenti preservati.

Le note successive sono lo storico delle lavorazioni precedenti.

---

## Aggiornamento 17 novembre 2026 — applicazione cambi e stelle

Completati Modifica rosa / Salva modifiche / Annulla, listone aggiunte e rimozione calciatori; pulsante Applica e salva su proposte automatiche e su obiettivi. Nuovo endpoint apply-changes con controllo proprietà, prezzi/ruoli/budget, transazione e lock/versione per impedire doppie applicazioni e sovrascritture obsolete. Dopo un'applicazione la rosa viene rivalutata. Giudizio descrittivo e stelle da 0,5 a 5, a mezze stelle, basati sullo score medio esistente. 279 test + 20 subtest passati; browser desktop/mobile e concorrenza HTTP verificati. Tutte le rose temporanee di test eliminate, rose utente preservate. Dettagli in `reports/squad-changes-release-2026-11-17.md`. Server locale attivo su 8000; PID in `/tmp/fantagent-form-v3.pid`.

## Aggiornamento 17 novembre 2026 — rose e previsione

Completati contrasto Crea rosa / Valuta rosa / Previsione calciatore; Salva rosa dal generatore; sola rosa salvata ordinata P/D/C/A; listone nuova rosa paginato a 40; caricamento pulsanti e protezione richieste duplicate. Listone condiviso versionato su DB e nel warmup, memoizzazione confronti di squadra e frontiere per ruolo. Modello rosa v4.2: varianti casuali limitate nella sola creazione, score mostrati originali, benchmark deterministico. Valutazione browser ~0,91 s, combinazioni ~0,29 s. 255 test + 20 subtest passati; QA browser/manuale e permessi conclusa, rose temporanee eliminate. Nessuna chiamata al provider. Dettagli in `reports/rosters-release-2026-11-17.md`. Server locale attivo sulla porta 8000.

# Stato del progetto — 17 novembre 2026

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


## Interfaccia Forma semplificata — 17 novembre 2026

Rimossa la colonna Campione e il dettaglio "Campione sufficiente". Eliminata la
colonna Disponibilita: sotto il nome compaiono solo indisponibilita o situazioni
da verificare. Nessuna dicitura per assenze non segnalate. Guida breve su Forma
recente / Rendimento stagionale / In crescita / In calo; rimosse formule e pesi
dalla pagina. Le formule restano nel rapporto tecnico.

Le colonne Periodo recente / Periodo precedente mostrano un trattino quando
manca un confronto valido. Tooltip e Variazione spiegano pochi minuti nel
periodo recente/precedente, statistiche insufficienti o assenza di un periodo
precedente. Le due colonne sono compilate dal backend solo quando entrambi i
periodi permettono il confronto; un indice recente puo comunque essere presente.
Esempio verificato: Zalewski 309 minuti recenti contro 73 precedenti.
Nessuna modifica a formule, dati, soglie, snapshot o limiti dei piani.

Verificati Basic/Premium desktop e admin mobile, ricerca, segnalazioni, cambio
vista/finestra e filtri, senza errori JS o overflow documento. Evidenza:
`reports/form-simple-browser-2026-11-17.json`. Sintassi JS e diff check superati.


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

Import API-Football completato per Serie A 2026–2027 e 2025–2026, incluse statistiche
estese e profili aggiuntivi. Nessun import attivo rimasto da attendere.
Applicazione locale: http://127.0.0.1:8000/app. Marchio Tattica 90, backend FantAgent.

## Ultima consegna: identita, frontend e fonte principale

API-Football e la fonte sportiva principale; Fantacalcio.it resta per quote,
ruoli e voti/fantavoti. L'aggiornamento ordinario di squadra non usa piu Diretta.
“Aggiorna tutto” usa il bulk API in modalita `--incremental`, con cache a scadenze
differenziate e rispetto della quota. Diretta rimane storico/raccolta manuale.
Non e stato installato un nuovo cron API ne avviato un nuovo import statistico.

Fusi 940 record in 645 gruppi verificati, preservando ID canonici e alias dei
vecchi ID. Lewis Ferguson: 1852 -> 98, API 44814; Evan resta distinto.
Backup e manifest in `data/player_identity_backups/players-20261117T102611Z-4c1340ff.jsonl.gz`.
Migrazione 041 applicata. Rimane ambiguo Mamedi Doucoure (API 441134, Diretta 240/241):
non fondere senza ulteriori evidenze. Zero presenze/identita operative su MERGED.

Scheda unica: foto, anagrafica, stagione/competizione, KPI e grafico rating,
partite/indicatori espandibili, aggregati, Fantacalcio, quotazioni, disponibilita
e carriera. Varianti della competizione normalizzate, archivio legacy separato
quando il calendario diverge. Vecchi ID risolvibili; chiusura/cambio rapido sicuri.
Nuova voce “Dati completi”: 24 categorie e 76.794 record pubblici calcistici,
filtri e pagine server 30/40; campi completi espandibili. Restano le guardie Premium.
Contrasto corretto su pagine e scheda; nessuna segnalazione nei testi visibili
controllati automaticamente. Nessuna certificazione di accessibilita implicita.

Report aggiornato: [scheda, identita e frontend](reports/football-profile-release-2026-11-17.md).
Evidenze JSON e screenshot nella stessa cartella. AGENTS.md e google.png preservati.

## Dati e report

- Stagione attuale: calendario 380 gare, 110 concluse con statistiche complete,
  220 formazioni confermate, 5.268 righe presenza/panchina e 665 calciatori distinti.
- Stagione precedente: calendario e statistiche delle 380 partite concluse.
- Oltre 76.000 record nell’archivio JSONB: squadre, stadi, classifiche, dati partita,
  eventi, statistiche squadra anche per tempo, aggregati stagionali, profili, rose,
  infortuni, trasferimenti, allenatori, classifiche individuali e dati di carriera.
- xG squadra, gol prevenuti, possesso, corner e dati per tempo consultabili in
  “Dati completi”, insieme agli altri payload calcistici importati. Grafici di
  confronto dedicati restano una possibile estensione.
- Report: [dati e frontend](reports/api-football-report-2026-11-17.md),
  [catalogo campi](reports/api-football-fields-2026-11-17.csv),
  [inventario](reports/api-football-inventory-2026-11-17.json).
- Quota ultima verifica: 6.877/7.500 utilizzate, 623 residue. Chiave configurata solo
  in .env, escluso da Git e con permessi 0600. Limite locale allineato a 7.500;
  gli import continuano a rispettare quota giornaliera e limite al minuto.

## Database e integrita

Migrazioni 037–040 applicate: archivio risposte e dataset con indici, viste SQL per
statistiche stagionali/partita/eventi, metriche mancanti nullable e audit rose.
I dati originali sono conservati senza sostituire NULL con zero. Rose/anagrafiche
correnti e dati di carriera hanno etichette temporali esplicite, separate dai dati
storici di stagione. Le previsioni scaricate oggi non sono backtest storici.

Letture corrette: appartenenza delle squadre dal calendario della stagione, identita
calciatori per ID provider anche quando il nome e abbreviato o la fonte originaria
e diversa. Una sola query aggregata, senza letture aggiuntive per calciatore.
Confermate da rose ufficiali fresche 584 attivazioni e 3 appartenenze correnti,
con audit e verifica di idempotenza. Restano 25 profili senza un collegamento locale
certo: dati API conservati, nessuna fusione basata soltanto sul nome.

Statistiche SofaScore rimosse dal DB operativo dopo un nuovo backup verificato:
`data/provider_backups/sofascore-20261117T090630Z-d0fe341c.jsonl.gz`
e manifest `.jsonl.gz.manifest.json`. Zero righe nelle tabelle/fonte ritirate.
Nella stagione precedente 275 riferimenti legacy divergevano per data/squadre dal
calendario ufficiale sostitutivo: restano nel backup. Il DB operativo usa le 380
partite API. Dettaglio in `reports/api-football-legacy-retirement-2026-11-17.json`.
Non ripristinare quei riferimenti nelle letture attive senza verificarli.

## Verifiche e comportamento del sito

381 test passati, 30 subtest; warning delle dipendenze presenti. Controllati quote,
cache, autorizzazioni, transazioni, identita, stagioni, dati mancanti e algoritmi.
HTTP: statistiche attuali 3.489 righe giocate, precedenti 11.928; pagine da 40.
Forma: 218 calciatori consolidata, 395 Serie A. Basic mostra 7, Premium/admin la
classifica completa con paginazione. Analisi Inter risponde 200. Misure nel report
JSON dei controlli HTTP; non sono prove di carico in produzione.
Il server e stato riavviato con le letture corrette e la versione cache aggiornata.

Basic: 3 analisi/giorno, 7 Forma, 7 affari, una partita Probabili. Le guardie valgono
anche su cache, filtri, accessi diretti e rose salvate. Premium/admin senza tali limiti.
Banner e /premium attivi. Stripe non configurato: acquisto ancora disabilitato.

## Comandi e ripresa

```bash
.venv/bin/python import_api_football_full.py --season 2026-2027 --season 2025-2026
.venv/bin/python import_api_football_full.py --season 2026-2027 --incremental
.venv/bin/python import_api_football_full.py --season 2026-2027 --profiles-only
.venv/bin/python import_api_football_full.py --status
.venv/bin/python generate_api_football_report.py
```

Il bulk senza flag riusa le risposte persistenti; --refresh richiede un nuovo
scarico completo. Per uso ordinario preferire --incremental: aggiorna i dati
variabili con scadenze diverse e conserva le risposte storiche complete. La quota arresta il processo conservando i checkpoint. Per aggiornamenti
ordinari delle gare usare il delta `fantagent.py collect-api-football-league` senza
--full: evita di riscaricare dettagli gia completi. Il report non usa quota API.
Le conferme di rosa attiva richiedono stagione corrente, tutte le rose recenti,
identita univoche e audit; gli import storici non riattivano calciatori.

## Prossimi passi

1. Rifinire i confronti visuali: xG contro gol per squadra, minuti/titolarita
   per giornata, curve delle quotazioni quando disponibili piu import storici.
   Tutti gli indicatori API acquisiti sono gia consultabili in Dati completi.
2. Collegare i 25 profili alla rosa locale solo con identita verificabili.
3. Confronti tra stagioni e backtest senza dati futuri; calibrazione prima di
   presentare probabilita predittive. Nessuna accuratezza inventata.
4. Configurazione Stripe e test pagamenti; dominio/HTTPS, SMTP reale, attivazione e
   recupero account, monitoraggio, prove di carico e ripristino prima del pubblico.

AGENTS.md esistente preservato. google.png preesistente non toccato.

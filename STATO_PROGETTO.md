# Partite compatte, g3 e aggiornamento completo attivi - 2 dicembre2026

Aggiornato:2026-12-02T17:47:00.003308+01:00. Server PID66900; health/assetHTTP200; asset20261202-complete-refresh-1.
Richieste completate nel codice: duplicati incontri, dettaglio compatto senza Fonte, errore g3FV0, aggiornamento di tutti i riepiloghi quando si lancia il workflow.
4 gruppi duplicati per Serie A / Serie A (Italia) corretti nella vista: Inter-Genoa, Torino-Lazio, Como-Cagliari, Cagliari-Frosinone. Cache calendario versionata; nessun record sorgente cancellato.
Dettaglio23->8colonne, squadre separate, dettagli individuali e statistiche della partita apribili. Collegati duelli/falli/dribbling/passaggi gia archiviati. Browser1280/390senzaoverflow, filtri/tastiera/null/zeroverificati.
g3.xlsx:MuricV4-FV'-'-GS-4 = FV0; conversione solo se provata dai contributi. XLSX/CSV. Tutte5partite viaHTTPcomplete senza dubbi, SerieA7/lega3, Hybrid/max3.
WorkflowAPIRecent prima ometteva player_season/team_season/topscorers etc. Ora tutte sezioni dashboard piu dati recenti, rose/allenatori/trasferimenti/infortuni/previsioni; ricalcoloVT90 finale ed errori/quota parziali documentati. Rispostevuoteplayers/standings non cancellano snapshot precedenti.
Nuovi default:tutte5fonti e budget300 entrohardmax500; preferenze/programmi salvati preservati.
NON E STATO AVVIATO UN UPDATE REMOTO: i ranking correnti restano allo snapshot23nov fino al prossimo aggiornamento completo lanciato dall'utente. Standings era1dicembre. Non dichiarare gia freschi i dati o concluso un import live. Workflow testato offline; UI/HTTPsuarchivio reale.
127test+126subtest verdi; sintassiPython/JSverde; nessuna migrazione pendente.
Report:reports/compact-matches-complete-refresh-2026-12-02.md. Artefatti:data/runtime/compact-matches-2026-12-02/.
Nessun commit/push/deploy esterno. Avatar invariati dallo stato precedente.

---

# Tabellini senza duplicati e sostituzioni S.V. VT90 attivi - 2 dicembre 2026

Aggiornato: 2026-12-02T17:12:36.065406+01:00. Server PID 64289, health OK, asset20261202-sv-lineups-2.
Richieste completate: check completo nomi puntati/diacritici in Partite della stagione; Vasquez doppio; g4.xlsx; sostituzioni per TUTTI gli S.V. VT90 confermati, non soltanto meno di15min.
Audit43234 presenze/1532 gruppi,333 duplicati delle presenze rimossi nella ricostruzione,24 collegamenti ripetuti. Casi insufficienti/noncoerenti non forzati globalmente: elencati nel reportHTML/JSON. Nessuna cancellazione o fusione globale dei profili.
48 dettagli reali controllati incluse tutte22 partite Genoa2026-2027: nessun ID duplicato nella stessa squadra. Prevenuti anche duplicati sintetici da formazione (Sow/Paz).
Vasquez252 risolto a1825 nel catalogo e nei tabellini; giornata8 VT90 6,2. Nomi completi mostrati quando documentati.
Nuovo helper league_vt90_lineup_service.py: S.V. confermato/assenza accertata attiva cambio; dati insufficienti/identita mancante/partita provvisoria no. Originale e VT90 hanno XI distinti; panchina S.V. saltata, limite cambi e moduli rispettati. Modificatori e malus Mantra corretti nelle due formazioni.
Il vero g4.xlsx corrisponde aSerieA8 e passa tutte5 partite senza dubbi usando Hybrid/max3. L'ultima partita richiede cambio modulo3-5-2 ->3-4-3; non modificato il default di tutte le leghe.
202 test+47 subtest verdi, browser desktop/mobile390px, HTTP batch5 partite, card privata e vecchio abbinamento252 verificati. TuttiPython compilabili, JS syntax OK.
Report: reports/season-match-sv-fixes-2026-12-02.md e reports/season-match-players-audit-2026-12-02.html/.json.
Nota: reports VT90/Mantra precedenti descrivono lo stato anteriore a questa nuova richiesta; dove parlavano di stessi subentri o nessuna sostituzione perVT90 assente, la regola aggiornata distingue gli S.V. confermati dai dati mancanti.
Nessun commit/push/deploy/migrazione nuova. Non ripristinare controller in data/runtime/league-rules-work/: LIVE contiene i cambi successivi.
Avatar: stato precedente179 attivi/2408 mancanti, nessuna generazione in questo intervento. Quota tool indicata disponibile dal2dic16:36:26; non usare fallback a pagamento senza consenso esplicito.

---

# VT90 unico, Diretta e importazioni completati - 2 dicembre 2026

Aggiornato: 2026-12-02T16:18:46.226362+01:00.
Server attivo PID 60438 (verificare sempre data/runtime/web_import_center.pid); health HTTP 200.
Policy pubblica unica: campo vt90, etichetta VT90, nessuna dipendenza dal voto Diretta per il calcolo. FVT90 resta la variante con bonus/malus. Versione matematica vt90_v4.1 invariata. Asset 20261202-single-vt90-1.
Ostigard nel vero g7 (1).xlsx / incontro0 / SerieA11 ora ID1219 e VT90 6,7; calcolo completo e zero dubbi. Scheda con13 voti Diretta recuperati.
Audit diacritici Diretta:166 voti esistenti collegati,7 giocatori distinti,86 righe giocatore-stagione controllate. Report HTML/JSON disponibili.
Mantra e modificatori configurabili installati, inizialmente disattivati. Memoria nomi tra giornate; correzioni voti limitate a identico file/giornata nelle24h. MotaSV-Maldini e Milinkovic-Savic corretti.
Verifiche finali189 test+32 subtest verdi;5 scenari browser simulatore e pagina VT90 desktop/mobile verdi; sintassi Python/JS e test grafici verdi. Nessuna migrazione pendente.
Report dettagliati:
- reports/vt90-single-diretta-fixes-2026-12-02.md
- reports/mantra-modifiers-import-memory-2026-12-02.md
- reports/diretta-name-associations-audit-2026-12-02.html
Limiti test estranei preesistenti documentati nel report VT90; non affermare che tutta la suite storica e verde.
Nessun commit/push/deploy esterno. Non ripristinare il controller STAGED in data/runtime/league-rules-work/league_simulator.js: il controller LIVE ha gli ulteriori aggiornamenti VT90.
Avatar:179 cartoon-v2 attivi,2408 mancanti; nessuna nuova generazione in questo intervento. Quota tool indicata disponibile dal2 dicembre16:36:26 Europe/Rome; non attendere inutilmente e non usare fallback API/CLI a pagamento senza consenso esplicito. Checkpoint esistenti conservati.

---

# Guide GIF caricamento attive - 2 dicembre 2026

Aggiornato: 2026-12-02T12:43:57.825253+01:00.
Richiesta utente: usare le due GIF in ../esempi/guida_xls_jpeg per spiegare come ottenere immagine e XLSX.
Aggiunte due guide apribili sopra il selettore del file nel simulatore, con istruzioni, GIF su richiesta, avvio/stop, stop alla chiusura e link alla GIF grande. Nessun download/autoplay iniziale; responsive desktop/mobile.
Asset originali copiati byte per byte in app/web/static/league_guides/guida-immagine.gif e guida-excel.gif; esclusi ADS Windows. Nessuna modifica agli originali.
Verifica node --check e browser (CSS/JS reali, GIF da server locale HTTP200): tastiera, riproduzione/stop/chiusura, nessun autoplay o errore JS, nessun overflow a 390px. Screenshot in data/runtime/upload-guide-review/.
Asset versione 20261202-upload-guides-1, nessun riavvio backend necessario. Ricaricare la pagina per vedere le guide.
Report reports/upload-guides-2026-12-02.md. Nessun commit/push/deploy, nessuna migrazione o modifica alle regole.
Il controllo giornata precedente resta attivo anche su XLSX/CSV: verificato sul file originale per le partite indici 2 e 4, entrambe compatibili con Serie A 13 e giornata lega 9. Controllo sulla partita selezionata e al suo cambio.
Avatar e altri lavori conservano lo stato sottostante; nessuna generazione in questo intervento.

---

# Riconoscimento giornata screenshot attivo - 2 dicembre 2026

Aggiornato: 2026-12-02T11:58:37.854444+01:00.
Richiesta: capire automaticamente se lo screenshot e' precedente all'ultima giornata.
Implementato confronto prudente nella stagione selezionata tramite presenze esplicite e bonus/malus FV-V, mai voti editoriali contro VT90 o assenza dedotta da record mancanti. Numerazione lega e data file non sono Serie A.
Nuovo POST /api/league-simulator/{key}/detect-round, con policy pagina/proprieta'/scadenza/limite partita ospiti/season preservate. Risultato euristico: se differente propone la giornata e attende scelta prima del calcolo; se incerto mostra messaggio e mantiene scelta manuale. UI verifica upload e cambio partita.
I due screenshot originali riconosciuti entrambi come giornata Serie A 13 via HTTP isolato. Test sintetico vecchio turno propone 7 mentre selezionato 13. Suite 104 test +110 subtest passati; 18 test nuovi dedicati ricontrollati. Browser con API simulate verifica scelte/attesa/nessun errore/390px.
Server locale PID 45815, health OK, versione asset 20261202-round-detection-1. Per provare ricaricare pagina e screenshot.
Report reports/round-detection-2026-12-02.md; prove private in data/runtime/screenshot-2026-12-02/round-*.
Nessuna migrazione, nessun commit/push/deploy. Avatar ancora 179/2408, reset quota indicato oggi 16:36:26 Europe/Rome; nessun fallback API autorizzato o riavvio automatico.

---

# Import immagini e review panchine completati - 2 dicembre 2026

Aggiornato: 2026-12-02T11:34:39.107929+01:00.
Cause comuni corrette: OCR colonne nomi/badge numerici/trattini effettivi, prefissi espliciti come Martinez Jo., identita' Kevin Carlos scoped al simulatore, dubbi limitati alle riserve che possono entrare. I voti realmente incerti restano da verificare; assenza VT90 non provoca sostituzioni.
Nuova sezione privata Panchine e subentri per Excel e immagini, tutte le riserve in ordine e titolare sostituito evidenziato; nessun dettaglio panchina nuovo nei link pubblici.
Due immagini WhatsApp del 2 dicembre confrontate con l'Excel: 89 righe coincidenti, 45 riserve, zero dubbi. Totali originali 66-77 e 70-77. Subentri: Provedel/Martinez Jo., Cambiaso/Mancini; Karlstrom/Samardzic, Ze Pedro/Belghali, Ndour/De Bruyne.
Validazione: 73 test e 110 subtest passati, compilation Python/node, nessuna migrazione pendente, HTTP upload/calcolo su schema DB isolato e rendering browser desktop/mobile con CSS reale; nessun overflow/taglio panchine/errore JS.
Server locale attivo PID 42546 (verificare pidfile e health prima di intervenire), asset 20261202-import-review-2. L'utente deve ricaricare la pagina e ricaricare i file: i vecchi import non sono stati sovrascritti.
Report dettagliato reports/import-review-fixes-2026-12-02.md; prove private ignorate Git in data/runtime/screenshot-2026-12-02/.
Avatar: tentativo in questa sessione ancora HTTP429 quota; restano 179 completati e 2408 mancanti. Reset indicato 2026-12-02 16:36:26 Europe/Rome. Primo Samuel Mbangula API346866. Nessun fallback API a pagamento autorizzato, nessuna ripresa automatica. Obiettivo avatar ancora incompleto.
Nessun commit/push/deploy. Nessun dato account o import privato preesistente modificato.

---

# Tentativo di ripresa - 2 dicembre 2026

Verifica 2026-12-02T03:49:27.884897+01:00: builtin image_gen ancora HTTP429 usage_limit_reached. Quota indicata in ripristino oggi 2 dicembre alle 16:36 Europe/Rome. Avatar presenti: 179; mancanti con foto: 2408. Checkpoint aggiornato, primo Samuel Mbangula API346866. Nessuna nuova immagine creata e nessun passaggio API a pagamento autorizzato.

---

# Ripresa avatar: quota esaurita, 179 completati - 1 dicembre 2026

Ultima richiesta utente: riprendere da dove interrotto. Verifica eseguita nuovamente alle 2026-12-01T22:51:17.206661+01:00. Il tool built-in risponde ancora HTTP429 usage_limit_reached. Quota indicata in ripristino il 2026-12-02T16:36:26+01:00 (Europe/Rome). Nessuna scelta esplicita per API/CLI a pagamento: non interpretare il semplice riprendi come autorizzazione a fatturazione API separata.

Stato verificato: 179 avatar cartoon-v2 salvati e attivi; 2408 con foto reale ancora da generare. 730 sagome e 1 conflitto restano con illustrazione neutra. Checkpoint esatto: data/runtime/player_avatars/resume-checkpoint.json, catalogo in catalogue.json. Primo mancante: 346866 Mbangula Samuel. Tutti i prompt individuali sono gia' persistiti. I file presenti prevalgono sugli stati della vecchia coda; non rigenerarli.

Tutte le chiamate dei vecchi lotti sono concluse. Monitor periodico fermato al blocco quota. Non esiste una ripartenza automatica locale/schedulata. Alla prossima richiesta leggere prima checkpoint e quota, poi chiamare built-in image_gen solo per i mancanti, con lo stile gia' approvato. install_player_avatar.py --style cartoon-v2 copia e valida gli asset, senza sovrascrivere quelli presenti. Per exec_command con session_id attendere write_stdin fino all'exit effettivo.

Audit caratteri gia' completato; controllate anche 107 righe di profili storici per le abbreviazioni non risolte: nessun altro nome completo verificabile. Conteggi del report invariati. Nessun aggiornamento dati/import globale avviato.

---

# Avatar cartoon v2 approvati e audit caratteri - 1 dicembre 2026

Richiesta attiva: sostituire TUTTE le foto dei calciatori con avatar originali. L'utente ha chiesto un tratto piu' chiaramente cartoon anche nelle miniature; ha visto i due nuovi esempi e confermato: "ho visto le anteprime ok vanno bene cosi puoi farlo su tutti". Non chiedere un'altra approvazione dello stile. Conservare carnagione, capelli, barba e tratti principali dalle foto; nessun volto inventato per le sagome. Non usare subagenti.

Stile attivo approvato: cartoon-v2, contorni marcati, colori piatti, testa grande e forme semplificate. Le prime illustrazioni illustrated-v1 sono state superate dalla richiesta successiva: NON continuare quella coda. Restano conservate separatamente; le nuove immagini hanno priorita' nelle schede.

Implementazione gia' attiva:
- PlayerAvatarService restituisce solo immagini locali: app/web/static/player_avatars/cartoon-v2/ID.png, poi la prima versione se presente, altrimenti neutral.png. Nessuna foto remota nel browser.
- PlayerProfileService sostituisce identity.photo e restituisce i metadati avatar; frontend con sfondo adatto alla trasparenza e iniziali nascoste quando l'immagine e' caricata.
- Ultimo PID web salvato in data/runtime/web_import_center.pid; verificare processo e /api/health. Per avviare Python usare il percorso .venv/bin/python SENZA risolvere il symlink con Path.resolve(), altrimenti si perde il virtualenv.
- Browser reale mobile 390px verificato sul nuovo Kone': URL cartoon-v2, immagine caricata, iniziali nascoste, nessun overflow o errore JS, zero richieste alle foto remote. Screenshot data/runtime/player_avatars/browser/kone-cartoon-mobile.png. Verifica miniatura 72/96/180px in output/player_avatar_previews/cartoon-v2/thumbnail-check.png.
- 20 test nomi/avatar e 21 subtest passati; suite piu' ampia precedente: 110 test e 36 subtest prima dell'ultimo test di priorita' stile. Compilazione e node --check eseguiti sulle modifiche precedenti.

Generazione ANCORA IN CORSO, non dichiarare completato tutto il catalogo:
- Inventario globale: 3318 profili, 2587 foto reali utilizzabili, 730 sagome generiche e 1 conflitto (C. Balentien API336928 vs profilo Manuel Valletta), escluso dalla generazione. Rose 2026-2027 prima, 2025-2026 poi, resto dell'archivio dopo.
- Stato persistente: data/runtime/player_avatars/catalogue.json (ignorato Git). File presenti nella cartella cartoon-v2 sono la verita' sul completamento. generation_state running_cartoon_v2 / reserved_cartoon_v2 / queued_cartoon_v2 indica lotti in corso o in coda, non immagini completate. Una coda complessiva compatta e' salvata in data/runtime/player_avatars/queue-cartoon-v2.json; tutti i prompt individuali sono gia' persistiti. Una sessione interrotta richiede prima confrontare i file e poi liberare soltanto prenotazioni rimaste senza lavoro.
- Prompt base e approvazione: output/player_avatar_previews/cartoon-v2/prompts.json. Prompt per persona: data/runtime/player_avatars/prompts/cartoon-v2/ID.json.
- Built-in image_gen, UNA chiamata per persona. Foto identita' come immagine 1; cartoon-v2/22147.png come immagine 2 SOLO per lo stile, mai per carnagione o lineamenti. Sfondo realmente trasparente. Nessun filtro Python/CSS o sostituto SVG.
- install_player_avatar.py --api-id ID --source /mnt/c/Users/antonello.federico/.codex/generated_images/.../exec-UUID.png --style cartoon-v2 valida RGBA/trasparenza, copia nel progetto e aggiorna il catalogo con flock; conserva l'originale. Non rigenerare un asset gia' presente.
- prepare_player_avatars.py prepara riferimenti, senza chiamate AI/API a pagamento. Aggiornamenti dei riferimenti protetti da lock e merge per non sovrascrivere installazioni concorrenti. Tutti i riferimenti gia' scaricati.
- .venv/bin/python report_player_avatars.py aggiorna galleria, progress.json e prompt-set.json in output/player_avatar_previews/cartoon-v2/. Rigenerarlo prima del resoconto finale. output/player_avatar_previews/index.html apre la nuova galleria.
- Se il tool built-in fallisce davvero, la skill imagegen consente il fallback CLI SOLO dopo scelta esplicita dell'utente; necessita OPENAI_API_KEY. Non inventare un blocco e non passare silenziosamente a SDK/API.
- Attenzione orchestrazione: exec_command puo' restituire session_id e output gia' stampato prima dell'exit definitivo. Attendere write_stdin fino a exit_code presente: undefined non e' un fallimento. Falso errore rilevato per Ranieri API31642: file RGBA valido e catalogo ready, conservato. Prima coda lunga conclusa dopo 37 invii (36 segnalati riusciti + quel falso errore), poi riavviata sui soli 2404 file ancora assenti.
- Gli store JS di functions.exec di una cella ancora in esecuzione non sono disponibili alle altre celle fino al suo completamento. Non dipendere da prompt/metadata salvati in una cella in corso: leggere i file o uno store di una cella completata.

Audit nomi COMPLETATO:
- Estesi normalizzazione e ripristino verificato a lettere baltiche e balcaniche condivise; ricerca equivalente ASCII/diacritici. Correzioni SOLO in lettura; nessuna fusione globale, modifica a voti/presenze o riscrittura dei payload.
- PlayerNameService.VERSION full_names_v3_baltic_balkan invalida le precedenti cache.
- Report aggiornato reports/player-names-baltic-audit-2026-12-01.html e .json: 119 abbreviazioni, 55 espanse, 61 senza prova sufficiente, 3 da verificare; 10 nomi con caratteri nordici (6 visualizzazioni aggiornate); 23 con lettere presenti negli alfabeti baltici (20 aggiornate); 41 con lettere balcaniche condivise (39 aggiornate). Gruppi sovrapposti, non dedurre nazionalita' e non sommare.
- Esempi: Kolašinac, Samardžić, Pulišić, Šutalo, Sučić, Modrić, Đurić. Un conflitto di grafia Seid Korać / Korač: conservato Korać. Tre errori di codifica distinti dalle grafie corrette.
- La richiesta precedente su Koné/Lulli e sul modulo Excel e' gia' completata e collaudata (vedere sotto). Nessuna nuova modifica ai dati statistici nel lavoro avatar.


---

# Audit nomi, associazioni Koné/Lulli e anteprime avatar - 1 dicembre 2026

Richieste utente: correggere Konè M. e Lulli nel simulatore, controllare tutti i nomi abbreviati nelle statistiche e le grafie con Å/Ø/Æ/Ö/Þ/Ð; riferire chi e' stato modificato. Richiesta successiva ancora in corso: sostituire tutte le foto con avatar illustrati originali, ispirati alle foto per lineamenti, capelli, barba e colore della pelle.

Nomi e simulatore COMPLETATI e attivati:
- Koné: listone 5589 / API 22147 / vecchia identita SofaScore 974087; Lulli: listone 7599 / API 598615 / SofaScore 1955992. Collegamenti solo nel simulatore tramite ID provider, senza fusioni globali. Risolti automaticamente anche i vecchi ID nelle associazioni private gia' salvate. Verificati ruolo e squadra nei dati locali; nel simulatore il ruolo del listone prevale sul ruolo statistico: Lulli resta D senza modificare il modello VT90.
- Identita' Ondoa collegata tramite Diretta hGEv3TTu / API 421859, con dieci presenze informative coincidenti. Nessun altro collegamento dedotto dalla sola somiglianza del nome.
- Il pulsante Applica correzioni comunica l'esito; nei dubbi la selezione segue l'ID canonico restituito dal server, evitando che un vecchio ID lasci il menu vuoto.
- PlayerNameService ricava in lettura nomi completi dai profili della stessa identita' API e ripristina grafie nordiche verificabili. Statistiche, rose, VT90 e profili conservano gli ID e i dati originari. Nessuna modifica a players.name, presenze, voti o payload originali. Ricerche statistiche/VT90 e confronti nomi gestiscono varianti come Ostigard/Østigård, Laerke/Lærke, Thorir/Þórir e Gudmundsson/Guðmundsson.
- Audit ripetibile: .venv/bin/python audit_player_names.py. 20 squadre per stagione: 635 giocatori 2026-2027 e 628 nel 2025-2026. 119 identita' abbreviate distinte nell'unione delle rose: 55 nomi completati, 61 senza dati sufficienti, 3 da verificare (J. Vasquez, C. Balentien, F. Tomori). Di questi, nella stagione attuale erano 67 abbreviati, 21 con statistiche giocate; 10 nomi ora espansi, 9 con statistiche giocate. Non presentare tutti i 119 come giocatori con presenze o duplicati accertati.
- 10 nomi con caratteri nordici controllati. Sei visualizzazioni aggiornate: Frese -> Martin Sønder Frese; Laerke -> Hjalte Morel Lærke; Tornqvist Noel -> Törnqvist Noel; Højlund -> Rasmus Winther Højlund; Comert Eray -> Cömert Eray; Karlstrom Jesper -> Karlström Jesper. Il controllo riguarda i caratteri, non un'origine etnica/nazionale dedotta. Gli altri quattro mantengono gia' la grafia corretta. Tre casi di codifica corrotta distinti dalle lettere nordiche nel report.
- Report completo dei nomi e degli eventuali candidati non confermati: reports/player-names-audit-2026-12-01.html e .json. Mostra cambi di visualizzazione, non unioni di identita'.

Verifiche:
96 test unittest passati e 54 pytest con 28 subtest; i gruppi possono sovrapporsi, non sommare come numero di test unici. Tre vecchi test di autorizzazione dipendevano dalle impostazioni reali/Clerk: isolati solo nei test con una policy esplicita, senza modifiche reali ad accessi o account. Warning di dipendenze presenti.
Excel originale via HTTP in schema isolato, catalogo VT90 reale: cinque confronti completi, zero dubbi. Vecchi ID 502/515 risolti, associazioni canoniche ricordate e riutilizzate. VT90 calibrati 13a: Koné 7,3; Lulli 7,5 (puro 7,6). Statistiche HTTP: ricerca Manu Kone, Emanuele Lulli, Ostigard e Karlstrom restituisce i nomi corretti. Schede reali verificate anche direttamente.
Browser desktop/mobile con frontend reale e risposte controllate: conferma correzioni, vecchio ID -> selezione canonica conservata, voto corretto, dubbi risolti, zero errori JS/overflow. Screenshot in data/runtime/name_review/, ignorati da Git.
Compilazione Python, node --check e git diff --check validi. Nessuna migrazione pendente. Nessun import rilanciato o quota/account reale alterato.

Server locale aggiornato dopo verifica dell'assenza di import attivi: health 200, PID in data/runtime/web_import_center.pid (ultimo 9505), log data/runtime/web_names_fix.log. Rileggere e verificare PID/processo prima di riavviare. Script simulatore versionato 20261201-names-5; Ctrl+F5 nel browser prima di aggiornare un confronto aperto.

Avatar ANCORA DA COMPLETARE:
L'utente ha scelto avatar originali, poi precisato di usare le foto per somiglianza e carnagione. Avvisato che un effetto/illustrazione derivata non garantisce da solo i diritti sulla foto di riferimento; nessuna licenza dichiarata risolta.
Usata skill imagegen, strumento built-in (nessuna API key o API a pagamento separata). Create due anteprime, NON una sostituzione di tutto il catalogo:
- output/player_avatar_previews/22147-kone.png
- output/player_avatar_previews/18967-ostigard.png
Trasparenza RGBA verificata, 1254x1254. Foto di riferimento lette e conservate soltanto in data/runtime/avatar_references/ (ignorate). Il riferimento Lulli 598615 e' una sagoma generica: non inventare carnagione/lineamenti.
Galleria: output/player_avatar_previews/index.html; prompt esatti e provenienza: prompts.json. Copie nel progetto, originali generati lasciati sotto C:/Users/antonello.federico/.codex/generated_images/01a231a9-3ae3-79a0-9413-4ecad0aee195/.
Domanda di preferenza stile inviata tramite input asincrono: stile illustrato attuale o cartone piu' semplice. Nessuna risposta ancora registrata al checkpoint. L'utente aveva delegato inizialmente la scelta dell'effetto: non trasformare questa preferenza facoltativa in un requisito di approvazione imposto dalla skill. Nessuna regola della skill impone approvazione per le altre immagini.
Le foto nell'app restano quelle precedenti: NON dichiarare tutti gli avatar generati o installati. Il riferimento effettivo alle foto e' in player_profile.js (p.photo), restituito da PlayerProfileService/profile_identity. Per proseguire servono generazione delle restanti immagini, gestione neutra di foto assenti, installazione degli asset e verifica browser dell'app. Built-in per default, una chiamata per asset; CLI/API massiva soltanto se l'utente la sceglie esplicitamente, come prescritto dalla skill. Non usare filtri Python/CSS o placeholder vettoriali al posto delle illustrazioni richieste.
Nessun deploy, push, pubblicazione o cancellazione.

---

# Excel giornata 9: modulo iniziale e modulo finale distinti - 1 dicembre 2026

File segnalato: astapiazza-2026-2027_formazioni_784052_g9.xlsx, nella cartella esempi esterna al progetto. Errore riprodotto: Favasuli tabbacchini dichiara 4-3-3, ma i ruoli degli undici iniziali sono 3-4-3. Il modulo dichiarato coincide con quello raggiunto dopo i subentri Hybrid: non era corretto rifiutare l'intera giornata.

Parser Excel/CSV: verifica undici titolari, un portiere, limiti e moduli Classico validi; ricava il modulo iniziale dai ruoli e conserva quello diverso del file in declared_formation. Non modifica giocatori, voti o panchina. Risultato e link condiviso mostrano un avviso sul modulo dichiarato e su quello iniziale; campo dei dettagli rinominato Modulo iniziale. Versioni script aggiornate per evitare cache precedenti. Controlli di totali, risultati, identita e disponibilita VT90 conservati.

Verifica del file originale: tutte le cinque partite caricate. Con Hybrid, massimo cinque sostituzioni, nessuna riserva d'ufficio, primo gol 66/intervallo 4/fattore campo 0, ricostruiti esattamente tutti i dieci totali e i cinque risultati originali. Favasuli: 64,5 punti con dieci giocatori e cambio 3-4-3 -> 4-3-3. Questa verifica riguarda i dati originali: non certifica disponibilita o correttezza dei VT90 della giornata.

67 test passati su simulatore, automatico, sostituzioni e screenshot; nuovi casi Excel/CSV, modulo finale dopo subentri, moduli invalidi, conservazione delle righe, controllo totali e upload/prepare/calculate HTTP. File originale verificato anche via HTTP in schema DB isolato (201/200/200), con catalogo VT90 simulato e nessuna quota/account reale modificati. Python compilato, due controlli node --check validi, nessuna migrazione pendente. Browser desktop/mobile: avviso visibile, escaping nomi, nessun overflow o errore JS. Screenshot sintetici ignorati in data/runtime/module_review/.

Server locale aggiornato dopo verifica dell'assenza di import attivi; health 200, script aggiornato servito. PID scritto in data/runtime/web_import_center.pid (ultimo 5679), log data/runtime/web_module_fix.log. Rileggere e verificare il PID prima di riavviare. Nessun import rilanciato, nessun file Excel originale modificato, nessuna pubblicazione o deploy.

---

> Stato aggiornato al 1 dicembre 2026: Simulatore Lega VT90 con confronto automatico, associazioni ricordate, calcolo in inferiorità numerica, cambio modulo Traditional/Hybrid/Dynamic e riserva d’ufficio configurabile. PNG con formazioni affiancate e voti. Migrazioni fino alla 059 applicate. Dettagli e verifiche in [RIPRESA_LAVORI.md](RIPRESA_LAVORI.md).

# FantAgent - Stato progetto 17/08/2026

Versione applicativa corrente: `0.3.0`.

## Obiettivo

FantAgent riceve il nome di una squadra e costruisce un database storico
multi-fonte per fantacalcio, Sorare, scouting e previsione delle formazioni.

La pipeline resta separata per responsabilità:

```text
CLI -> Service -> Collector -> Parser -> DTO -> Repository -> Database
```

Diretta.it è la prima fonte implementata, non la fonte unica futura.

## Stack

- Python
- PostgreSQL
- SQLAlchemy
- Playwright
- BeautifulSoup
- Typer
- Rich
- WSL2

## Raccolta Diretta funzionante

- risoluzione della squadra dal nome;
- rosa completa e sincronizzazione giocatori attivi/inattivi;
- profili giocatore;
- partite paginate;
- partite ufficiali e amichevoli;
- normalizzazione della stagione calcistica;
- amichevoli estive attribuite alla stagione successiva;
- separazione partite di club e nazionali;
- minuti, titolare/subentrato, gol, assist e voto;
- cartellini;
- parate e tiri affrontati per i portieri;
- panchina, non convocato e infortunato;
- storico infortuni completo;
- salvataggio idempotente senza duplicare le osservazioni.
- checkpoint su database dopo ogni giocatore;
- tentativi automatici e pausa configurabile tra profili;
- report finale con profili completati e da riprovare.

## Database

Tabelle principali:

- `teams`
- `players`
- `player_external_identities`
- `matches`
- `appearances`
- `player_stats`
- `player_injuries`
- `events`
- `sources`
- `lineups`
- `player_scores`
- `starter_predictions`
- `prediction_runs`
- `schema_migrations`

Migrazioni applicate:

- `001_player_match_stats.sql`
- `002_appearance_substitutions.sql`
- `003_appearance_played.sql`
- `004_match_competition_scope.sql`
- `005_player_injuries.sql`
- `006_player_injury_sync.sql`
- `007_starter_predictions.sql`
- `008_prediction_runs.sql`
- `009_player_external_identity.sql`
- `010_player_external_identities.sql`
- `011_match_schedule.sql`
- `012_player_team_memberships.sql`
- `013_prediction_transfer_context.sql`
- `014_player_merges.sql`
- `015_player_tactical_profiles.sql`

## Stato Napoli

- 34 giocatori nella rosa Diretta attiva;
- 34/34 profili con partite di club 2025/26 raccolte;
- 1.580 osservazioni 2025/26 lette nell'ultimo lotto completo;
- 1.474 osservazioni inserite e 106 aggiornate;
- zero profili falliti dopo la raccolta completa;
- 34/34 profili con storico infortuni sincronizzato;
- 340 episodi storici d'infortunio salvati;
- 13 prossime partite 2026/27 salvate dal calendario;
- nessun giocatore senza campione nella raccolta 2026/27;
- Gilmour attualmente infortunato al ginocchio, rientro indicato
  il 01/08/2026;
- Meret attualmente attivo.
- prossimo incontro: Napoli-Osasuna, 05/08/2026 alle 18:30.

Gli 8 record legacy duplicati sono stati riconciliati con le identità
Diretta canoniche. I record origine sono conservati con stato `MERGED`.
Caprile e Kvaratskhelia sono stati marcati `INACTIVE` perché non presenti
nella rosa corrente. L'audit non segnala più record legacy attivi o
possibili duplicati.

## Ruoli tattici FotMob

FotMob è la seconda fonte attiva ed è responsabile esclusivamente dei
ruoli tattici:

- 30/34 giocatori della rosa Diretta associati;
- posizione principale e posizioni alternative;
- identità FotMob salvata separatamente;
- nessuna modifica della rosa basata sulla sola fonte FotMob;
- fallback al reparto generale per i quattro profili non associati;
- gerarchie dirette per ruolo tattico;
- slot tattici nei moduli supportati.
- mapping FotMob esplicito per i nomi ambigui, incluso Fiorentina (`8535`);
- retry anche sulla navigazione iniziale della squadra, oltre ai profili dei
  singoli calciatori.
- raccolta rosa/fixture HTTP-first con fallback Playwright limitato da timeout;
  verificata sul Como con 30 giocatori e 13 fixture senza renderer.
- storico infortuni limitato alle stagioni raccolte, mantenendo gli eventi
  aperti che attraversano il confine iniziale.
- comando `prune-injuries` con anteprima e applicazione esplicita per
  riallineare anche i dati importati in precedenza.

## Disponibilità

Stati normalizzati:

- `active`
- `injured`
- `suspended`
- `not_called`
- `unused_bench`
- `unknown`

Lo storico infortuni sincronizzato è prioritario rispetto alla deduzione
dall'ultima partita. Ogni stato espone fonte e data dell'ultimo controllo.

Le assenze per infortunio non abbassano la percentuale storica di
titolarità. L'indisponibilità azzera invece la probabilità attuale,
conservando separata la probabilità sportiva di base.

## Modello titolarità v1.3

Modello euristico e trasparente:

- 50% titolarità nelle ultime 5 osservazioni;
- 20% titolarità nelle ultime 10;
- 15% presenza nelle ultime 10;
- 15% minuti nelle ultime 10;
- infortuni esclusi dal campione storico;
- infortunio o squalifica corrente: probabilità finale 0%;
- per una partita bersaglio usa la disponibilità prevista alla sua data;
- confidenza calcolata sulla dimensione del campione.
- completamento del campione con la squadra precedente per i nuovi
  acquisti;
- penalizzazione temporanea di probabilità e confidenza finché non
  aumentano le partite con il nuovo club;
- esclusione automatica dei giocatori non più nella rosa attiva.
- peso decrescente per recenza, con priorità alle ultime quattro partite;
- priorità alla stagione corrente, comprese le amichevoli estive;
- peso fortemente ridotto per le osservazioni nella squadra precedente.

Non è ancora un modello ML e non considera ancora avversario, allenatore,
ruolo tattico preciso, calendario ravvicinato o formazione annunciata.

## Gerarchie e probabile formazione

Gerarchie disponibili per reparto:

- portieri;
- difensori;
- centrocampisti;
- attaccanti.

Moduli supportati:

- `4-3-3`
- `3-4-3`
- `3-5-2`
- `4-2-3-1`

I ruoli sono ancora ampi. Terzino, centrale, mediano, trequartista e ala
richiederanno una fonte con posizioni tattiche più dettagliate.

## Comandi principali

```bash
# Rosa, partite e statistiche
python fantagent.py collect Napoli --season 2026-2027

# Raccolta storica robusta dell'intera rosa
python fantagent.py collect Napoli --season 2025-2026 \
  --official-only --scope club --retries 2 --delay 1

# Storico infortuni di tutta la rosa
python fantagent.py collect Napoli --injuries

# Club e nazionale separati
python fantagent.py matches Napoli --scope club
python fantagent.py matches Napoli --scope national

# Riepilogo e ranking
python fantagent.py summary Napoli --season 2026-2027
python fantagent.py ranking Napoli --season 2026-2027

# Infortunati
python fantagent.py injuries Napoli --active-only

# Probabilità individuale
python fantagent.py predict-starters Napoli --season 2026-2027

# Gerarchie e formazione
python fantagent.py depth-chart Napoli --season 2026-2027
python fantagent.py lineup Napoli --season 2026-2027 --formation 4-3-3

# Analisi integrata
python fantagent.py analyze Napoli --season 2026-2027 --formation 4-3-3 --save-prediction

# Analisi strutturata per API e dashboard
python fantagent.py analyze Napoli --season 2026-2027 --json

# Salvataggio e consultazione snapshot previsionali
python fantagent.py predict-starters Napoli --season 2026-2027 --save --next-match
python fantagent.py prediction-history Napoli --player Politano
python fantagent.py evaluate-predictions RUN_ID
python fantagent.py evaluate-ready --season 2026-2027
python fantagent.py evaluate-ready --season 2026-2027 --apply

# Prossime partite
python fantagent.py fixtures Napoli --season 2026-2027

# Entrate e uscite osservate nella rosa
python fantagent.py roster-history Napoli

# Anteprima e applicazione riconciliazione
python fantagent.py reconcile-players Napoli
python fantagent.py reconcile-players Napoli --apply

# Ruoli tattici da FotMob
python fantagent.py tactical-roles Napoli --collect

# Carico calendario e rischio rotazione
python fantagent.py schedule-load Napoli --season 2026-2027

# Squalifiche e altre indisponibilità
python fantagent.py availability Napoli --active-only

# Importazione completa della Serie A
python fantagent.py collect-league "Serie A" \
  --season 2026-2027 --previous-season --full

# Stato e copertura dell'importazione
python fantagent.py league-status "Serie A" --season 2026-2027

# Aggiornamento settimanale incrementale
python fantagent.py collect-league "Serie A" \
  --season 2026-2027 --full --incremental

# Qualità e copertura dati
python fantagent.py audit Napoli --season 2026-2027
```

Tutti i comandi, le opzioni e le combinazioni consigliate sono documentati
in [CLI_REFERENCE.md](CLI_REFERENCE.md).

## Limiti noti

- il campione estivo 2026/27 contiene attualmente due amichevoli:
  le probabilità hanno quindi confidenza bassa;
- la stagione 2025/26 include anche le precedenti squadre dei giocatori
  arrivati successivamente al Napoli: il modello v2 dovrà pesare
  continuità, trasferimenti e adattamento alla nuova squadra;
- il ruolo Diretta è generico e non basta per collocare precisamente
  i giocatori sul campo;
- le squalifiche hanno un collector ufficiale Lega Serie A; convocazioni e
  indisponibilità non disciplinari non hanno ancora collector automatici;
- il rischio rotazione da calendario è al momento un indicatore informativo
  e non modifica direttamente la probabilità di titolarità;
- gli snapshot possono essere associati automaticamente alla prossima partita
  salvata e valutati con copertura, accuratezza e Brier score;
- `prediction-metrics` aggrega le valutazioni per squadra, stagione, versione
  del modello o ultime N osservazioni.
- `compare-models` confronta versioni diverse soltanto sulle partite comuni,
  con accuratezza pesata e Brier score.
- `snapshot-ready` genera in modalità batch gli snapshot mancanti per le
  partite imminenti ed evita duplicati squadra/partita/modello.
- `prediction-cycle` orchestra snapshot, valutazioni automatiche e dashboard
  delle metriche, con anteprima predefinita e modalità `--apply`.
- le esecuzioni reali del ciclo hanno lock esclusivo, recupero dei lock
  obsoleti e storico JSONL con durata, risultato ed errori.
- `data-freshness` misura età della rosa e copertura/età degli infortuni;
  `prediction-cycle --apply` blocca automaticamente le squadre obsolete,
  salvo deroga esplicita `--allow-stale`.
- `league-status` separa i totali del run dalla copertura della stagione
  corrente e precedente; gli ID FotMob delle squadre Serie A ambigue sono
  risolti esplicitamente.
- primo collector SofaScore operativo per identità partita, lineup, modulo,
  presenze e statistiche avanzate disponibili; Como-Paris FC validata.
- `lineup` usa di default il modulo recente ponderato (`--formation auto`)
  e mantiene il 4-3-3 soltanto come fallback senza storico.
- servizio e timer `systemd --user` installabili per l'esecuzione giornaliera
  del ciclo previsionale, con procedura di disinstallazione.

## Validazione Celtic-Milan

- Celtic-Milan 2-2 validata come caso SofaScore completo.
- Riconciliati 20 calciatori del Milan e salvate le statistiche individuali.
- Aggiunto l'alias sorgente `AC Milan -> Milan`.
- Confermati i moduli Celtic 4-3-3 e Milan 3-4-2-1.
- Verificata l'idempotenza tramite external ID SofaScore.

## Import SofaScore incrementale di campionato

- Aggiunto `collect-sofascore-league` per le 20 squadre configurate.
- La modalità predefinita importa soltanto gli external ID non ancora
  presenti; `--full` forza il ricontrollo.
- Supportati `--since`, `--resume`, `--dry-run`, `--team-limit` ed
  `--event-limit`.
- Checkpoint atomico separato in `data/sofascore_checkpoints/`.
- Deduplicazione delle partite condivise tra due squadre nello stesso run.
- Anteprima reale Atalanta 2026-2027: 30 eventi scoperti, 2 nuovi selezionati.
- Aggiunti `sofascore-matches` per trovare match ID e copertura dati e
  ordinamenti configurabili in `sofascore-stats`.

## Prossimi passi

1. Automatizzare le convocazioni e le indisponibilità non disciplinari.
2. Integrare nel modello il rischio rotazione solo se il backtest lo supporta.
3. Automatizzare il refresh mirato delle sole squadre risultate obsolete.

## Dashboard web MVP

- Aggiunta API FastAPI sopra i Service esistenti.
- Dashboard responsive con panoramica, metriche e checkpoint.
- Elenco squadre con rosa, partite e indisponibilità.
- Pagina analisi con freschezza e probabile formazione.
- Import Diretta e SofaScore avviabili come job in background.
- Stato e log dei job aggiornati tramite polling.
- API SofaScore per indice partite e statistiche avanzate.
- Avvio locale con `python fantagent.py web`.
- Sezione statistiche con gli stessi filtri di `summary` e `matches`.
- Profili giocatore con aggregato stagionale, dettaglio partite, infortuni
  e dati SofaScore.
- Console web allowlist per i 36 comandi operativi di `CLI_REFERENCE.md`.
- Cancellazione dei job dalla UI con terminazione del gruppo Playwright.
- Deduplicazione multi-fonte delle presenze: Diretta alimenta minuti e
  presenze, SofaScore arricchisce la gara senza raddoppiare i conteggi.
- Normalizzazione centralizzata dei nomi squadra con protezione U23 e
  deduplicazione di sicurezza per data/risultato/fonte.
- La media minuti esclude le presenze prive di minutaggio e pubblica la
  copertura del campione utilizzato.

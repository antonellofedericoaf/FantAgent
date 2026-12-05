# Correzioni Statistiche, Forma e accessi - 3 dicembre 2026

ATTIVO sul server PID 89601. Applicata migrazione060_page_catalogue_and_simulation_trials.sql. Health e accessi pubblici verificati.

Statistiche: contatore Milan13gareSerieA, Gila11presenze964min, Diawara6presenze396min. Corrette letture nomi dalle formazioni usando identità provider già presenti e alias dei profili; S.Bocoum API467860 è Diawara406. Nessuna riscrittura dell'archivio grezzo. Etichette Milan/ACMilan unificate in dettaglio. SerieA e SerieA(Italia) contano insieme. Riepilogo cache versionato.

Forma: form_v7_3_explicit_sv. Gli S.V. espliciti del provider (games.rating:null in oggetto presente) sono esclusi dalle presenze con fantavoto e dalla relativa media, mantenendo presenze e minuti effettivi. I voti veramente mancanti continuano a bloccare la valutazione, senza inventare voti. Finestre e pesi IFF invariati. KoloMuani/Mbangula recente e Isaksen/EspositoFP/Ghilardi stagionale ora confrontabili; contatori SVvisibili. Snapshot recentall/recentSerieA/stagionale2026-2027 già preparati.

Impostazioni: catalogo pagine principali e sottosezioni TatticaListone/Forma. Admin fissi Panoramica,Importazioni,RevisioneVT90,Analytics,Utenti,Strumenti,Daticompleti con righe non modificabili. Assoluti degli undici pubblici per intero senza anteprima7affari; prezzo/trend inizialmente admin ma configurabili. API filtrata perkind autorizzato; permessi anche nel frontend. Basic3simulazioni distinte per account configurabili, ricalcoli/correzioni/stessofile gratuiti, blocco concorrenza atomico. Premium/admin senza limite di prova; demoospiti preesistente conservata.

UI: Tattica Listone e Analisi Tattica90; rimossi Ruolitattici e aggiornaruolimancanti; aggiornafonti admin. Strumenti6collegamenti, console richiusa e contrasto corretto. Daticompleti in fondo ad Amministrazione. Analytics registra sottopagine e mostra etichette leggibili.

Verifiche:172test mirati passati più3testquote simulatore, inclusa concorrenza; sintassiPython/JS e migrazione verificate. Browser ospite/mobile390 e Basic/Premium/Admin1440 passati senzaerrori; sessioni sospese403. Report reports/dashboard-data-check-2026-12-03.json e dashboard-browser-2026-12-03.json. Snapshot/screenshot dashboard-settings,tools,public-eleven-mobile-2026-12-03.png. Un vecchio player_summary_test.py dipende da conteggi fissi del database reale Napoli ormai cambiati; non è un test isolato.

Affari: formula _assessment e hash invariati; nessuna modifica al cacciatore di plusvalenze. Avatar restano191, nessun job di generazione attivo. Punto recupero/eccezioni sotto15 ancora precedente lavoro pendente, non incluso in v4.2.

---


# Scheda unica e fonte sportiva principale — 17 novembre 2026

## Cosa cambia

API-Football e la fonte sportiva principale. Il flusso ordinario **Aggiorna tutto**
usa `import_api_football_full.py --incremental`: calendario, dati partita,
aggregati, rose, classifiche, disponibilita e carriera. Diretta rimane consultabile
come storico e come raccolta manuale dell'amministratore. Fantacalcio.it rimane
la fonte per quotazioni, ruoli e voti/fantavoti; i rating API non li sostituiscono.
Nessuna attivazione di nuovi cron o nuovi import statistici API-Football durante questa verifica.

Le scadenze della cache variano: un'ora per calendario/classifica/assenze correnti,
sei ore per aggregati e gare recenti, un giorno per rose/trasferimenti,
una settimana per dati di carriera. Le partite storiche complete non vengono
riscaricate; una risposta storica parziale puo essere ricontrollata. Le previsioni
incrementali riguardano i prossimi dieci giorni. Restano quota e checkpoint.

## Identita e conservazione

Fusi 940 record in 645 gruppi verificati, mantenendo gli ID canonici e gli ID dei
fornitori. Gli ID precedenti rimangono alias. Esempio: `1852` apre Lewis Ferguson,
ID canonico `98`, provider `44814`; Evan Ferguson resta distinto.
Sono stati riallineati 16.474 presenze, 34.125 record dell'archivio,
1.232 righe formazione e altri riferimenti; zero presenze o identita operative
rimaste su un calciatore con stato MERGED. Gli audit di rosa mantengono gli ID
originari, risolvibili tramite alias. I prossimi import usano i profili completi,
non le sole iniziali, per riconoscere persone gia registrate.

Backup verificato prima della transazione:
`data/player_identity_backups/players-20261117T102611Z-4c1340ff.jsonl.gz`,
con manifest, conteggi e SHA-256. Include anche i record canonici interessati.
Dettaglio: [registro fusioni](player-identity-merge-2026-11-17.json).
Non sono stati modificati account, credenziali o rose private degli utenti.

Resta un caso ambiguo: Mamedi Doucoure, API `441134`, due identita Diretta
(`240` e `241`) e data di nascita assente. Non unito automaticamente.
I profili API privi di una corrispondenza locale possono essere consultati dal
loro ID esterno, senza inventare collegamenti. Restano da verificare i 25 profili
senza identita locale certa nella rosa corrente, gia segnalati nel report import.

## Dati disponibili nel frontend

La scheda unica si apre da tutte le tabelle e anche dai vecchi ID. Comprende foto
con fallback, anagrafica, filtro stagione/competizione, riepilogo, grafico rating,
partite espandibili con indicatori completi, aggregati stagionali, Fantacalcio.it,
quotazioni storiche, infortuni, trasferimenti e carriera dove presenti.
Le varianti “Serie A” e “Serie A (Italia)” confluiscono nello stesso riepilogo.
Le righe legacy non compatibili con il calendario API sono consultabili separatamente
e non vengono sommate. NULL resta distinto da zero; le panchine non sono presenze.

**Dati completi** espone i payload calcistici delle 24 categorie archiviate
(76.794 record, 47 combinazioni categoria/stagione), con filtri, ricerca, schede
espandibili e paginazione server da 30/40. Include xG squadra, gol evitati,
possesso, corner e dati per tempo, eventi, rose, stadi, allenatori, classifiche e
palmares. Tutti i campi dei payload sono consultabili; gli indicatori principali
hanno anche un riepilogo. Le date mostrate provengono dalla raccolta originale,
quando disponibile, non dalla sola riapertura della pagina.

Non sono esposti archivi di account, token, intestazioni API, backup o cache
tecniche. Le analisi derivate e le funzioni Premium conservano le autorizzazioni.
Rose/anagrafiche correnti, storico di stagione e carriera hanno etichette distinte;
le previsioni raccolte oggi non sono dati utilizzabili per un backtest storico.

## Verifiche

- 381 test e 30 subtest passati; warning delle dipendenze presenti.
- 47 combinazioni archivio/stagione controllate via HTTP; tutte 200.
- Basic, Premium e admin: scheda dai vecchi ID, cambio stagione, zero errori JS,
  nessun overflow a 390 px. Foto reale visualizzata.
- Cambio rapido calciatore, chiusura durante il caricamento, escaping dei dati,
  pagine disgiunte e dimensione 40 verificati.
- Senza sessione 401; Basic su endpoint amministrativi 403.
- Contrasto: zero segnalazioni nel controllo automatico dei testi visibili delle
  15 viste dashboard e della scheda. Non e una certificazione di accessibilita.
- Lewis Ferguson: 11 presenze/990 minuti nel 2026–2027; 27/1.608 nel 2025–2026,
  coerenti con gli aggregati locali del fornitore.

Evidenze: `football-profile-ui-2026-11-17.json`,
`football-profile-edgecases-2026-11-17.json`, `football-archive-http-2026-11-17.json`,
`contrast-audit-2026-11-17.json` e screenshot desktop/mobile in questa cartella.

## Visualizzazioni consigliate

1. Grafico gol fatti/subiti contro xG di squadra, con copertura dei dati indicata.
2. Minuti e titolarita per giornata, per distinguere continuita e rientri.
3. Curva quotazione e variazione per import: utile quando saranno disponibili
   piu rilevazioni storiche, senza inventare prezzi passati.

Restano fuori da questa consegna configurazione Stripe, SMTP di produzione,
dominio/HTTPS e prove di carico/ripristino prima della pubblicazione.

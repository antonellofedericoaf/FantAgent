# FantAgent

FantAgent raccoglie e normalizza dati calcistici per fantacalcio, Sorare,
scouting e previsione delle formazioni.

Lo sviluppo attuale usa Diretta.it come prima sorgente e PostgreSQL come
archivio. L'architettura è predisposta per aggiungere fonti indipendenti.

```text
CLI -> Service -> Collector -> Parser -> DTO -> Repository -> Database
```

## Requisiti

- Python 3.14+
- PostgreSQL
- Playwright con Chromium
- variabili database nel file `.env`

Installazione:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
python -m app.database.migrate
```

## Avvio rapido

```bash
# Raccolta delle partite
python fantagent.py collect Napoli --season 2026-2027

# Raccolta dello storico infortuni
python fantagent.py collect Napoli --injuries

# Analisi integrata
python fantagent.py analyze Napoli \
  --season 2026-2027 \
  --formation 4-3-3 \
  --save-prediction
```

## Comandi

```text
collect             aggiorna rosa, partite e infortuni
matches             mostra le osservazioni partita
summary             aggrega minuti e statistiche
ranking             calcola il ranking FantAgent
injuries            consulta lo storico infortuni
predict-starters    stima la probabilità di titolarità
depth-chart         genera le gerarchie per reparto
lineup              seleziona un probabile undici
analyze             produce l'analisi integrata
audit               controlla copertura e qualità dati
prediction-history  consulta gli snapshot del modello
doctor              verifica ambiente, database e migrazioni
evaluate-predictions valuta un run contro la formazione reale
fixtures             mostra le prossime partite salvate
```

Usare `python fantagent.py COMMAND --help` per tutte le opzioni.

## Separazione club e nazionale

I comandi che lavorano sulle partite accettano:

```bash
--scope club
--scope national
--scope all
```

Il valore predefinito è `club`, quindi le partite in nazionale non
contaminano ranking e probabilità del club.

## Stagioni e amichevoli

La stagione usa il formato `YYYY-YYYY`. Le amichevoli di luglio e agosto
vengono attribuite alla nuova stagione calcistica:

```bash
python fantagent.py collect Napoli \
  --season 2026-2027 \
  --friendlies-only
```

## Probabilità di titolarità

Il modello corrente (`starter_probability_v1.1`) è euristico e
trasparente. Combina:

- titolarità nelle ultime 5;
- titolarità nelle ultime 10;
- presenza nelle ultime 10;
- minuti nelle ultime 10;
- disponibilità corrente.

Quando lo snapshot è associato a una partita, la disponibilità viene
valutata alla data prevista dell'incontro.

Gli infortuni non riducono la titolarità storica. Un giocatore
attualmente indisponibile conserva la probabilità base, mentre la
probabilità finale viene portata a zero.

Per salvare uno snapshot:

```bash
python fantagent.py predict-starters Napoli \
  --season 2026-2027 \
  --save
```

Quando è noto l'identificativo della prossima partita:

```bash
python fantagent.py predict-starters Napoli \
  --season 2026-2027 \
  --save \
  --next-match

python fantagent.py evaluate-predictions RUN_ID
```

## Output JSON

L'analisi integrata può essere consumata da API e dashboard:

```bash
python fantagent.py analyze Napoli \
  --season 2026-2027 \
  --json
```

## Stato e roadmap

Lo stato completo, i limiti noti e i prossimi sviluppi sono documentati
in [STATO_PROGETTO.md](STATO_PROGETTO.md).

## Test offline

La suite che non effettua richieste di rete si esegue con:

```bash
python offline_test_suite.py
```

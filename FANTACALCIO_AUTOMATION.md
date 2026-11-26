# Importazione settimanale Fantacalcio.it

Lo scheduler parte con il backend e controlla ogni cinque minuti se è martedì,
tra le 07:00 e le 10:59 nel fuso Europe/Rome. Backend e PostgreSQL devono restare
in esecuzione durante questa finestra; lo scheduler non è un servizio esterno.

- FANTACALCIO_AUTO_IMPORT=false disabilita l'automazione, abilitata per default.
- La stagione segue il calendario calcistico; FANTACALCIO_IMPORT_SEASON permette
  di impostarla esplicitamente (per esempio 2026-2027).
- Un lock PostgreSQL evita esecuzioni simultanee tra worker dello scheduler.
- Quotazioni e statistiche vengono controllate separatamente: dopo un errore viene
  ritentata solo la parte mancante, al controllo successivo nella stessa finestra.
- Un import riuscito invalida le cache locali di Fantacalcio e della forma;
  gli altri worker aggiornano la loro cache alla scadenza del TTL.
- Se il backend resta spento per l'intera finestra, l'admin può importare i dati
  manualmente oppure attendere il martedì successivo.

I test usano mock, senza scaricare dati o modificare account:

```bash
.venv/bin/python -m pytest -q saas_regression_test.py
```

I log riportano gli errori delle singole importazioni. Non inserire credenziali,
token o configurazioni SMTP nei log o nel repository.

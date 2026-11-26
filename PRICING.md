# Prezzi Premium — aggiornamento 23 novembre 2026

Il riferimento corrente e 2,99 euro al mese. Le tre durate sono implementate nel selettore Premium, nel checkout e nei controlli server. Prezzo base e sconti restano modificabili dall’admin; una modifica vale per i nuovi acquisti e conserva gli abbonamenti gia sottoscritti.

| Durata | Sconto sul totale dei mesi | Addebito anticipato |
| --- | ---: | ---: |
| Mensile | 0% | 2,99 euro ogni mese |
| Semestrale | 30% | 12,56 euro ogni sei mesi |
| Annuale | 60% | 14,35 euro ogni anno |

Gli importi sono calcolati dal server con arrotondamento ai centesimi del totale, non della rata equivalente mensile. Ogni offerta si rinnova automaticamente con la stessa periodicita. L’annuale costa 1,79 euro piu del semestrale con i valori correnti.

## Stato verificato

Stripe e configurato soltanto in ambiente test locale. Pagamenti dal checkout ospitato, attivazione tramite webhook, rinnovi delle tre durate, rinnovo fallito, recupero pagamento e cancellazioni sono stati verificati. La pagina segnala la modalita test. Nessun pagamento reale abilitato.

La disdetta a fine periodo conserva Premium fino alla scadenza; cancellazione immediata o pagamento fallito lo revocano. Un pagamento successivamente confermato ripristina il piano. Un checkout completato non concede Premium da solo. Gli accessi manuali Premium e admin restano separati dalla fatturazione.

Cambiare durata o prezzo invalida il vecchio checkout aperto. Richieste contemporanee riutilizzano la stessa sessione; dopo la cancellazione e possibile riabbonarsi. Prezzi e durate del webhook devono corrispondere al catalogo del corretto account e ambiente Stripe.

Evidenze: [collaudo del 23 novembre](reports/billing-verification-2026-11-23.json).

## Avvio locale e prossimi passi

Usare http://127.0.0.1:8000/premium. Il listener deve rimanere attivo durante le prove:

```bash
.venv/bin/python stripe_test_listener.py
```

Il comando riusa il percorso CLI locale salvato in `.env`, verifica la chiave test, configura il segreto del webhook e inoltra gli eventi. Dopo una modifica alla configurazione riavviare il server. Le credenziali restano in `.env`, escluso da Git, e non vengono stampate dal listener.

Prima degli incassi reali restano configurazione Stripe live, URL pubblico HTTPS, webhook pubblico e verifica dell’ambiente pubblicato. Non cambiare in live soltanto per riprendere il lavoro locale.

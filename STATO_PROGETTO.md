# FantAgent - Stato progetto 27/07/2026

## Obiettivo
Creare un agent per fantacalcio che dato il nome di una squadra:
- raccolga partite ufficiali e amichevoli
- analizzi titolari e minuti giocati
- calcoli gol e assist
- generi probabilità formazione titolare
- produca report fantacalcio aggiornati

## Fonti dati

Priorità:

1. Opta / Stats Perform
   - partite ufficiali

2. Siti ufficiali squadre

3. Social ufficiali
   - X
   - Instagram

4. Diretta.it
   - soprattutto amichevoli e formazioni

## Stack

- Windows 11
- WSL2
- Python
- PostgreSQL
- SQLAlchemy
- Playwright
- Typer
- GitHub SSH

## Database

Database:
fantagent_db

Tabelle:

- teams
- players
- matches
- appearances
- events
- sources
- lineups
- player_scores


## Funzionante

✅ Database PostgreSQL

✅ SQLAlchemy

✅ Collector test

✅ Player Score Engine

Esempio:
Romelu Lukaku

matches: 1
minutes: 90
starter_probability: 100%
goals: 1
fantasy_index: 85


✅ Lineup gestione

✅ Rosa giocatori

Aggiunte colonne:

players:
- role
- depth_order
- status


## Collector creati

app/collectors

- base
- diretta
- official
- opta
- social
- manager


## Git

Repository:

https://github.com/antonellofedericoaf/FantAgent

Branch:

develop

SSH GitHub configurato.

Ultimo comando eseguito:

git push -u origin develop


## Prossimo step

Creare CLI con Typer.

Comando previsto:

fantagent team Napoli


Flusso:

team
 |
 collector
 |
 database update
 |
 analysis
 |
 report


Installare:

pip install typer rich


Creare:

app/cli/main.py

fantagent.py


Obiettivo finale:

fantagent team Napoli --season 2026


Output:

- probabile XI
- indice titolarità
- minuti
- gol
- assist
- fonti utilizzate
- report fantacalcio

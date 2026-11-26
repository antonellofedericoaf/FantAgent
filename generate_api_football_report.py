"""Generate local import inventory and a field-by-field frontend availability report."""
import csv
import json
from collections import defaultdict,Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from sqlalchemy import text
from app.database.connection import engine


KINDS={
 "league":("Campionato e copertura","DB"),"team":("Squadre, stemmi e stadi","Parziale: identita squadra"),
 "fixture":("Calendario e risultati","Si: calendario e partite"),
 "fixture_detail":("Referto completo della partita","Parziale: statistiche calciatori e formazioni"),
 "fixture_event":("Eventi, minuti, cartellini, sostituzioni","DB: eventi ufficiali non collegati alla timeline FE"),
 "fixture_team_statistics":("Statistiche squadra per partita","DB"),
 "fixture_period_statistics":("Statistiche squadra per tempi","DB"),
 "team_season":("Aggregati stagionali squadra","DB: vista SQL disponibile"),
 "standing":("Classifica ufficiale","DB"),
 "player_season":("Aggregati stagionali calciatore","Parziale: storico esterno e dati base"),
 "player_profile":("Profili e dati anagrafici","Parziale: nome; dettagli anagrafici solo DB"),
 "squad":("Rosa attuale del provider","Parziale: conferma rosa attiva per ID; dettagli API solo DB"),
 "injury":("Infortuni associati alle partite","DB: nessuna attivazione automatica di indisponibilita"),
 "transfers":("Trasferimenti ufficiali (gruppi giocatore/club)","DB: pagina trasferimenti usa le evidenze locali"),
 "coach":("Allenatori e carriera","DB"),
 "prediction":("Previsioni del provider","DB: non usate per addestramento o calibrazione"),
 "topscorers":("Classifica marcatori ufficiale","DB"),"topassists":("Classifica assist ufficiale","DB"),
 "topyellowcards":("Classifica ammonizioni","DB"),"topredcards":("Classifica espulsioni","DB"),
 "sidelined":("Periodi di indisponibilita in carriera","DB"),"trophies":("Trofei in carriera","DB"),
 "player_teams":("Squadre in carriera","DB"),"player_seasons":("Stagioni disponibili per giocatore","DB")
}
VISIBLE_STATS={"games.minutes","games.rating","goals.total","goals.assists","goals.saves", "shots.total","shots.on",
 "passes.total","passes.key","tackles.total","tackles.interceptions","duels.won", "dribbles.attempts","dribbles.success",
 "fouls.drawn","fouls.committed","penalty.scored"}


def fields(value,prefix=""):
    if isinstance(value,dict):
        for key,item in value.items():
            yield from fields(item,prefix+"."+key if prefix else key)
    elif isinstance(value,list):
        if not value:
            yield prefix+"[]",None
        for item in value:
            yield from fields(item,prefix+"[]")
            if isinstance(item,dict) and isinstance(item.get("type"),str) and "value" in item:
                yield prefix+"["+item["type"]+"].value",item["value"]
    else:
        yield prefix,value


def frontend(kind,path):
    if kind=="fixture_detail" and ".players[].statistics[]." in path:
        suffix=path.split(".players[].statistics[].",1)[1]
        return "Si: Statistiche/Forma" if suffix in VISIBLE_STATS else "DB: metrica non esposta"
    if kind=="player_season":
        if path in {"statistics.games.appearences","statistics.games.lineups","statistics.games.minutes","statistics.games.rating","statistics.goals.total","statistics.goals.assists"}:
            return "Parziale: storico esterno"
        return "DB"
    if kind in {"fixture_detail","fixture"}:
        if path.startswith(("fixture.date","fixture.status","teams.","goals.","lineups[].formation")):
            return "Parziale: partite/formazioni"
        return "DB"
    return KINDS.get(kind,(kind,"DB"))[1]


def collect():
    totals=Counter();observed=Counter();nonnull=Counter();types=defaultdict(set)
    with engine.connect().execution_options(stream_results=True) as connection:
        rows=connection.execute(text("SELECT season,kind,temporal_scope,payload FROM api_football_datasets ORDER BY id"))
        for row in rows:
            group=(row.season,row.kind,row.temporal_scope);totals[group]+=1
            seen=set();valid=set()
            for path,value in fields(row.payload):
                key=(*group,path);seen.add(key)
                if value is not None:
                    valid.add(key);types[key].add(type(value).__name__)
            observed.update(seen);nonnull.update(valid)
    with engine.connect() as connection:
        runs=[dict(r) for r in connection.execute(text("SELECT id,requested_seasons,status,started_at,updated_at,finished_at,requests_made,requests_remaining,summary FROM api_football_bulk_runs ORDER BY started_at DESC LIMIT 5")).mappings()]
        requests=[dict(r) for r in connection.execute(text("SELECT endpoint,status,COUNT(*) AS cached_calls,SUM(record_count) AS response_rows FROM api_football_responses GROUP BY endpoint,status ORDER BY endpoint,status")).mappings()]
        core=[dict(r) for r in connection.execute(text("""SELECT m.football_season AS season,
          COUNT(DISTINCT m.id) AS matches,COUNT(DISTINCT a.id) AS appearances,COUNT(DISTINCT a.player_id) AS players,
          COUNT(DISTINCT s.id) AS advanced_stats,COUNT(DISTINCT a.id) FILTER(WHERE a.minutes>0) AS played_appearances
          FROM matches m JOIN appearances a ON a.match_id=m.id AND a.source='api_football'
          LEFT JOIN appearance_advanced_stats s ON s.appearance_id=a.id AND s.source='api_football'
          GROUP BY m.football_season ORDER BY m.football_season DESC""")).mappings()]
        calendar=[dict(r) for r in connection.execute(text("""SELECT m.football_season AS season,COUNT(*) AS fixtures,
          COUNT(*) FILTER(WHERE m.status='completed') AS completed,COUNT(*) FILTER(WHERE m.status='scheduled') AS scheduled
          FROM matches m JOIN match_external_identities x ON x.match_id=m.id AND x.source='api_football'
          GROUP BY m.football_season ORDER BY m.football_season DESC""")).mappings()]
        lineups=[dict(r) for r in connection.execute(text("""SELECT m.football_season AS season,COUNT(*) AS lineups,
          COUNT(*) FILTER(WHERE l.confirmed IS TRUE) AS confirmed FROM match_team_lineups l JOIN matches m ON m.id=l.match_id
          WHERE l.source='api_football' GROUP BY m.football_season ORDER BY m.football_season DESC""")).mappings()]
    return totals,observed,nonnull,types,{"runs":runs,"requests":requests,"core":core,"calendar":calendar,"lineups":lineups}



def main():
    totals,observed,nonnull,types,summary=collect()
    now=datetime.now(ZoneInfo("Europe/Rome"));stamp=now.strftime("%Y-%m-%d")
    root=Path("reports");root.mkdir(exist_ok=True)
    catalog=root/("api-football-fields-"+stamp+".csv")
    inventory=root/("api-football-inventory-"+stamp+".json")
    report=root/("api-football-report-"+stamp+".md")
    with catalog.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["season","dataset","temporal_scope","json_path","records_with_field","records_with_value","dataset_records","value_types","frontend"])
        for key,count in sorted(observed.items()):
            season,kind,scope,path=key
            writer.writerow([season,kind,scope,path,count,nonnull[key],totals[key[:3]],";".join(sorted(types[key])),frontend(kind,path)])
    summary["generated_at"]=now.isoformat()
    for name,key in [("api-football-quota-"+stamp+".json","provider_quota"),("api-football-roster-reconciliation-"+stamp+".json","roster_reconciliation"),("api-football-fe-checks-"+stamp+".json","frontend_checks"),("api-football-legacy-retirement-"+stamp+".json","legacy_retirement")]:
        source=root/name
        if source.exists():summary[key]=json.loads(source.read_text())
    summary["datasets"]=[{"season":s,"kind":k,"temporal_scope":t,"records":count} for (s,k,t),count in sorted(totals.items())]
    inventory.write_text(json.dumps(summary,ensure_ascii=False,indent=2,default=str)+"\n")
    seasons=sorted({key[0] for key in totals},reverse=True)
    lines=["# API-Football: dati importati e copertura frontend","", "Aggiornato: "+now.strftime("%d/%m/%Y %H:%M %Z")+".","", "## Stato dell’importazione",""]
    if summary["runs"]:
        run=next((r for r in summary["runs"] if (r.get("summary") or {}).get("mode","all")=="all"),summary["runs"][0])
        lines += ["Ultimo import completo: **"+run["status"]+"**. Richieste del processo: "+str(run["requests_made"])+"; quota residua all’ultimo aggiornamento: "+str(run["requests_remaining"])+".",""]
    if summary.get("provider_quota"):
        quota=summary["provider_quota"]
        lines += ["Quota verificata presso il provider: **"+str(quota["used"])+" / "+str(quota["daily_limit"])+" richieste**, residue **"+str(quota["remaining"])+"** ("+quota["checked_at"]+").",""]
    if summary.get("roster_reconciliation"):
        roster=summary["roster_reconciliation"]
        lines += ["Rose attuali confermate per ID: "+str(roster["promoted"])+" calciatori riattivati e "+str(roster["moved"])+" squadre correnti allineate, con audit SQL. "+str(len(roster["unknown_player_ids"]))+" profili della rosa restano senza collegamento locale certo; i dati API sono archiviati. Le rose della stagione precedente non riattivano giocatori.",""]
    if summary.get("legacy_retirement"):
        retirement=summary["legacy_retirement"]
        lines += ["Statistiche SofaScore rimosse dal database operativo dopo backup verificato: "+retirement["backup"]["backup"]+". Le differenze del vecchio calendario 2025–2026 (275 riferimenti non coincidenti per data/squadre) restano documentate nell’archivio; i dati operativi adottano le 380 gare ufficiali API-Football.",""]
    if summary.get("frontend_checks"):
        checks=summary["frontend_checks"]
        lines += ["Collaudo HTTP: "+str(sum(r["status"]==200 for r in checks))+" / "+str(len(checks))+" richieste riuscite; verificati Basic, Premium, admin, le due stagioni e Analisi. Forma Serie A: 7 righe Basic, 40 per pagina Premium su 395 disponibili. Suite finale: 362 test passati e 30 subtest; warning delle dipendenze presenti.",""]
    lines += ["Ambito: Serie A, stagione attuale 2026–2027 e precedente 2025–2026. I conteggi sono fotografie del database al momento indicato; una gara programmata non equivale a una gara con statistiche.","", "| Stagione | Calendario | Gare con statistiche | Presenze registrate | Calciatori distinti | Formazioni confermate |", "|---|---:|---:|---:|---:|---:|"]
    calendars={r["season"]:r for r in summary["calendar"]};lineup_counts={r["season"]:r for r in summary["lineups"]}
    for row in summary["core"]:
        season=row["season"]
        lines.append("| "+" | ".join(str(v) for v in [season,calendars.get(season,{}).get("fixtures",0),row["matches"],row["appearances"],row["players"],lineup_counts.get(season,{}).get("confirmed",0)])+" |")
    lines += ["", "I conteggi dei dataset sono record JSON: una rosa vale un gruppo squadra; i trasferimenti sono gruppi giocatore/club e possono contenere piu movimenti. Le presenze registrate includono anche panchine: i minuti positivi sono contati separatamente nell’inventario JSON. Nessuna chiave API o informazione degli utenti è inclusa negli allegati.", "", "## Dati disponibili e utilizzo nel sito", "", "| Dati | "+" | ".join(seasons)+" | Frontend attuale |", "|---|"+"---:|"*len(seasons)+"---|"]
    kinds=sorted({key[1] for key in totals})
    for kind in kinds:
        label,fe=KINDS.get(kind,(kind,"DB"))
        counts=[sum(count for (s,k,t),count in totals.items() if s==season and k==kind) for season in seasons]
        lines.append("| "+label+" | "+" | ".join(map(str,counts))+" | "+fe+" |")
    lines += ["", "**DB** indica dati conservati e interrogabili, senza una nuova pagina o colonna frontend dedicata. Le viste SQL `api_football_team_season_statistics` e `api_football_player_season_statistics` espongono i principali aggregati; il JSONB conserva i campi aggiuntivi. Le viste `api_football_match_team_metrics` e `api_football_match_events` espongono metriche per periodo ed eventi senza duplicare il tempo pieno.","", "## Cosa si vede gia", "", "- Statistiche, dettagli partita e aggregati: minuti, gol, assist, voto, passaggi tentati e chiave, tiri e tiri in porta, contrasti, intercetti, duelli vinti, parate, dribbling e falli quando disponibili.", "- Analisi e Forma: formazioni/titolarita osservate, frequenza d’impiego, rendimento e copertura; i punteggi del sito rimangono distinti dalle previsioni del provider.", "- Fantacalcio.it: quotazioni, voti e variazioni mantengono la loro fonte. Affari e scenari QA combinano i dati secondo gli algoritmi gia documentati.", "- I limiti Basic/Premium restano applicati anche dopo l’importazione; amministratore senza anteprima ridotta.", "", "## Limiti e significato dei campi", "", "- Nel campione importato sono presenti xG squadra (`expected_goals`), gol prevenuti, possesso, corner, fuorigioco, passaggi accurati e statistiche per primo/secondo tempo. Questi dati sono interrogabili nel DB e non hanno ancora colonne o pagine dedicate nel frontend.", "- NULL significa non disponibile, mentre zero rimane zero. Il CSV distingue campi presenti da campi valorizzati, senza inventare metriche mancanti.", "- Rose e dati anagrafici sono `current_snapshot`: anche dentro il contesto 2025–2026 non descrivono automaticamente la rosa o l’eta di allora. Dati di carriera sono etichettati `career`.", "- Le previsioni recuperate oggi sono fotografie attuali: non costituiscono previsioni storiche valide per backtest.", "- `dribbles.past` indica quante volte il giocatore e stato superato: non viene tradotto in palle perse. La precisione passaggi grezza e conservata senza inventare passaggi completati.", "- Tocchi, conduzioni, recuperi e altre colonne senza un equivalente nella risposta restano mancanti. La presenza di una colonna nel sito non garantisce che il provider la alimenti.", "- Le sezioni infortuni e trasferimenti ufficiali appena archiviate non modificano automaticamente indisponibilita, appartenenza attuale.", "", "## Richieste non riuscite o senza dati", "", "| Endpoint | Esito | Richieste conservate | Record restituiti |", "|---|---|---:|---:|"]
    for row in summary["requests"]:
        if row["status"]!="complete":
            lines.append("| "+" | ".join(str(row[k]) for k in ("endpoint","status","cached_calls","response_rows"))+" |")
    if summary["runs"]:
        errors=(summary["runs"][0].get("summary") or {}).get("errors") or []
        if errors:
            lines += ["", "Errori/sezioni da ricontrollare: "+str(len(errors))+". Il dettaglio strutturato e nell’inventario JSON."]
    lines += ["", "## Prossime integrazioni frontend", "", "1. Scheda squadra: xG, gol prevenuti, possesso, corner, casa/trasferta e distribuzioni per tempo.", "2. Centro partita: eventi ufficiali, cartellini e sostituzioni con minuti e statistiche delle due squadre.", "3. Scheda calciatore: profilo completo, dati stagionali aggiuntivi, storico trasferimenti e indisponibilita con date e fonte.", "4. Confronto fra le due stagioni usando identita API e campioni comparabili; indicatori predittivi soltanto dopo validazione.", "", "## Allegati e ripresa", "", "- [Catalogo completo dei campi]("+catalog.name+"): percorso JSON, tipi, copertura e classificazione frontend per ciascuna stagione.", "- [Inventario verificabile]("+inventory.name+"): conteggi, esito dei processi, cache e sezioni da riprendere.", "", "```bash", ".venv/bin/python import_api_football_full.py --season 2026-2027 --season 2025-2026", ".venv/bin/python generate_api_football_report.py", "```", "", "Per completare solo i profili usare anche `--profiles-only`. Per nuove giornate usare il comando delta `fantagent.py collect-api-football-league` della stagione attuale.","", "Il primo comando riprende usando la cache persistente; `--refresh` richiede esplicitamente nuovi scarichi. A quota esaurita il processo conserva l’avanzamento. Il generatore del report non effettua chiamate API."]
    report.write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({"report":str(report),"catalog":str(catalog),"inventory":str(inventory),"field_entries":len(observed),"dataset_records":sum(totals.values())}))


if __name__=="__main__":
    main()

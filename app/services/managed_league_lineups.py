
"""Server deadlines, Berger rounds and frozen ownership for every submitted lineup."""
from collections import Counter
from copy import deepcopy
from app.services.managed_league_common import *
from app.services.managed_league_models import Lineup


def berger(team_ids):
    """One cycle, including explicit byes for odd participant counts."""
    ids=list(team_ids)
    if len(ids)%2:
        ids.append(None)
    rounds=[]
    for n in range(len(ids)-1):
        pairs=[]
        for i in range(len(ids)//2):
            a,b=ids[i],ids[-1-i]
            if n%2 and i==0:
                a,b=b,a
            if a is None:
                a,b=b,a
            pairs.append((a,b))
        rounds.append(pairs)
        ids=[ids[0],ids[-1],*ids[1:-1]]
    return rounds


def validate_lineup(lineup,players,rules):
    lineup=Lineup.model_validate(lineup) if not isinstance(lineup,Lineup) else lineup
    if set(lineup.starters+lineup.bench)!={p["player_id"] for p in players}:
        fail("La formazione deve includere soltanto tutti i 25 calciatori della tua rosa.",409)
    if lineup.formation not in rules["allowed_formations"]:
        fail("Modulo non consentito.")
    by_id={p["player_id"]:p for p in players}
    if rules["game_mode"]=="classic":
        counts=Counter(by_id[i]["role"] for i in lineup.starters)
        if counts["P"]!=1 or "-".join(str(counts[r]) for r in ("D","C","A"))!=lineup.formation:
            fail("Il modulo non corrisponde ai ruoli dei titolari.")
    else:
        from app.services.league_mantra_service import allocate_players
        chosen=[{**by_id[i],"key":str(i),"name":by_id[i].get("name","")} for i in lineup.starters]
        allocation=allocate_players(chosen,lineup.formation,initial=True)
        if allocation is None or allocation[0]:
            fail("I ruoli dei titolari non coprono il modulo Mantra.")
    return lineup


def freeze_due(c,sid):
    # A fixture moved earlier closes every competition before any market mutation.
    season_row=one(c,"SELECT season FROM league_seasons WHERE id=:s",s=sid)
    pending=rows(c,"""SELECT r.id,r.real_round,r.deadline FROM league_rounds r
        JOIN league_competitions cp ON cp.id=r.competition_id
        WHERE cp.season_id=:s AND r.locked_at IS NULL""",s=sid)
    if pending and season_row:
        earliest={}
        for f in fixtures(c,season_row["season"]):
            earliest[f["round"]]=min(earliest.get(f["round"],f["kickoff"]),f["kickoff"])
        for r in pending:
            date=earliest.get(r["real_round"])
            if date and date<r["deadline"]:
                run(c,"UPDATE league_rounds SET deadline=:d WHERE id=:r AND locked_at IS NULL",d=date,r=r["id"])
    rounds=rows(c,"""SELECT r.* FROM league_rounds r JOIN league_competitions cp ON cp.id=r.competition_id
        WHERE cp.season_id=:s AND r.locked_at IS NULL AND r.deadline<=now() ORDER BY r.deadline FOR UPDATE OF r""",s=sid)
    if not rounds:
        return
    roster=rosters(c,sid)
    by_team={}
    for p in roster:
        by_team.setdefault(p["team_id"],[]).append(p)
    for r in rounds:
        snapshot={t:players for t,players in by_team.items()}
        for tid,players in by_team.items():
            exists=one(c,"SELECT id FROM league_lineups WHERE round_id=:r AND team_id=:t",r=r["id"],t=tid)
            if not exists and r["rules"].get("missing_lineup")=="previous":
                old=one(c,"""SELECT l.* FROM league_lineups l JOIN league_rounds rr ON rr.id=l.round_id
                    WHERE l.team_id=:t AND rr.competition_id=:cp AND rr.deadline<:d
                    ORDER BY rr.deadline DESC LIMIT 1""",t=tid,cp=r["competition_id"],d=r["deadline"])
                if old and set(old["starters"]+old["bench"])=={p["player_id"] for p in players}:
                    try:
                        validate_lineup({k:old[k] for k in ("formation","starters","bench","captain_id","vice_captain_id")},players,r["rules"])
                    except (HTTPException,ValueError):
                        continue
                    run(c,"""INSERT INTO league_lineups(id,round_id,team_id,formation,starters,bench,captain_id,vice_captain_id)
                        VALUES(:i,:r,:t,:f,CAST(:a AS jsonb),CAST(:b AS jsonb),:cap,:vice)""",
                        i=uid(),r=r["id"],t=tid,f=old["formation"],a=dump(old["starters"]),b=dump(old["bench"]),cap=old["captain_id"],vice=old["vice_captain_id"])
                    run(c,"INSERT INTO league_lineup_history(round_id,team_id,payload) VALUES(:r,:t,CAST(:j AS jsonb))",
                        r=r["id"],t=tid,j=dump({"fallback":"previous","source_lineup":old["id"]}))
        run(c,"UPDATE league_rounds SET locked_at=now(),roster_snapshot=CAST(:j AS jsonb) WHERE id=:r",j=dump(snapshot),r=r["id"])


def scoped_round(c,sid,rid,lock=False):
    r=one(c,"""SELECT r.*,cp.type AS competition_type FROM league_rounds r
        JOIN league_competitions cp ON cp.id=r.competition_id
        WHERE r.id=:r AND cp.season_id=:s"""+(" FOR UPDATE OF r" if lock else ""),r=rid,s=sid)
    if not r:
        fail("Giornata della lega non trovata.",404)
    return r


class ManagedLeagueLineups:
    @staticmethod
    def calendar_options(lid,sid,user):
        with engine.connect() as c:
            _,s=season(c,lid,sid,user)
            games=fixtures(c,s["season"])
        grouped={}
        for game in games:
            grouped.setdefault(game["round"],[]).append(game)
        now=datetime.now(timezone.utc)
        available=[{"round":n,"deadline":min(f["kickoff"] for f in group)}
            for n,group in sorted(grouped.items()) if len(group)==10 and min(f["kickoff"] for f in group)>now]
        first=available[0]["round"] if available else None
        last=first
        for item in available[1:]:
            if item["round"]!=last+1:
                break
            last=item["round"]
        return {"fixtures":games,"available_rounds":available,"default_first":first,"default_last":last}

    @staticmethod
    def calendar(lid,sid,user,name,kind,numbers):
        if kind not in {"SCONTRI_DIRETTI","PUNTI_TOTALI"} or not 1<=len(numbers)<=38 or len(set(numbers))!=len(numbers):
            fail("Tipo di competizione o giornate non validi.")
        with engine.begin() as c:
            _,s=season(c,lid,sid,user,admin=True,lock=True)
            if kind=="PUNTI_TOTALI":
                mods=s["settings"]["modifiers"]
                if mods["midfield"]["enabled"] or any(v.get("enabled") and v.get("target")=="opponent" for v in mods.values() if isinstance(v,dict)):
                    fail("Nei punti totali usa modificatori individuali: non c'è un avversario per confronti o malus incrociati.")
            teams=rows(c,"SELECT id FROM league_teams WHERE season_id=:s ORDER BY name_key",s=sid)
            if s["status"]!="ACTIVE" or len(teams)<2:
                fail("Crea prima almeno due squadre." if s["settings"].get("roster_mode")=="listone" else "Importa prima almeno due rose complete.")
            allfixtures=fixtures(c,s["season"])
            deadlines={}
            now=datetime.now(timezone.utc)
            for number in sorted(numbers):
                group=[f for f in allfixtures if f["round"]==number]
                if len(group)!=10:
                    fail("Calendario Serie A incompleto per la giornata "+str(number)+". Aggiorna i dati.")
                deadlines[number]=min(f["kickoff"] for f in group)
                if deadlines[number]<=now:
                    fail("Puoi creare competizioni solo da giornate non ancora iniziate.")
            cp=uid()
            run(c,"INSERT INTO league_competitions(id,season_id,name,type) VALUES(:i,:s,:n,:t)",i=cp,s=sid,n=name,t=kind)
            cycle=berger([t["id"] for t in teams])
            for index,number in enumerate(sorted(numbers)):
                rid=uid()
                run(c,"""INSERT INTO league_rounds(id,competition_id,real_round,ordinal,deadline,rules)
                    VALUES(:i,:cp,:n,:o,:d,CAST(:j AS jsonb))""",
                    i=rid,cp=cp,n=number,o=index+1,d=deadlines[number],j=dump(s["settings"]))
                if kind=="SCONTRI_DIRETTI":
                    pairs=cycle[index%len(cycle)]
                    if index//len(cycle)%2:
                        pairs=[(b,a) if b else (a,b) for a,b in pairs]
                    for home,away in pairs:
                        run(c,"INSERT INTO league_matches(id,round_id,home_team_id,away_team_id) VALUES(:i,:r,:h,:a)",i=uid(),r=rid,h=home,a=away)
            log(c,sid,user,"CALENDARIO","Creata competizione "+name,{"competition_id":cp,"rounds":numbers,"type":kind})
        return {"competition_id":cp}

    @staticmethod
    def save(lid,sid,rid,tid,user,payload):
        with engine.begin() as c:
            league,s=season(c,lid,sid,user,lock=True)
            administrator=league["admin_user_id"]==user["id"] or user.get("role")=="admin"
            team=own_team(c,sid,tid,user,commissioner=administrator)
            # If kickoff moves earlier, the local fixture schedule is authoritative too.
            r=scoped_round(c,sid,rid,lock=True)
            games=fixtures(c,s["season"],r["real_round"])
            if games:
                earliest=min(f["kickoff"] for f in games)
                if earliest<r["deadline"]:
                    run(c,"UPDATE league_rounds SET deadline=:d WHERE id=:r AND locked_at IS NULL",d=earliest,r=rid)
                    r["deadline"]=earliest
            if r["locked_at"] or r["deadline"]<=datetime.now(timezone.utc):
                fail("Formazioni bloccate: è iniziata la prima partita della giornata.",409)
            validate_lineup(payload,rosters(c,sid,tid),r["rules"])
            previous=one(c,"SELECT * FROM league_lineups WHERE round_id=:r AND team_id=:t FOR UPDATE",r=rid,t=tid)
            if payload.revision!=(previous["revision"] if previous else 0):
                fail("Formazione modificata in un'altra finestra. Ricarica.",409)
            data=payload.model_dump()
            run(c,"""INSERT INTO league_lineups(id,round_id,team_id,formation,starters,bench,captain_id,vice_captain_id,submitted_by)
                VALUES(:i,:r,:t,:f,CAST(:a AS jsonb),CAST(:b AS jsonb),:cap,:vice,:u)
                ON CONFLICT(round_id,team_id) DO UPDATE SET formation=EXCLUDED.formation,starters=EXCLUDED.starters,
                bench=EXCLUDED.bench,captain_id=EXCLUDED.captain_id,vice_captain_id=EXCLUDED.vice_captain_id,
                submitted_at=now(),submitted_by=EXCLUDED.submitted_by,revision=league_lineups.revision+1""",
                i=uid(),r=rid,t=tid,f=data["formation"],a=dump(data["starters"]),b=dump(data["bench"]),cap=data["captain_id"],vice=data["vice_captain_id"],u=user["id"])
            admin_submission=administrator and team["user_id"]!=user["id"]
            run(c,"INSERT INTO league_lineup_history(round_id,team_id,actor_id,payload) VALUES(:r,:t,:u,CAST(:j AS jsonb))",
                r=rid,t=tid,u=user["id"],j=dump({**data,"admin_submission":admin_submission}))
            if admin_submission:
                log(c,sid,user,"FORMAZIONE_ADMIN","Formazione salvata dall’amministratore per "+team["team_name"],
                    {"team_id":tid,"round_id":rid,"revision":payload.revision+1})
        return {"saved":True,"revision":payload.revision+1}

    @staticmethod
    def view(lid,sid,rid,tid,user):
        with engine.begin() as c:
            league,s=season(c,lid,sid,user,lock=True)
            administrator=league["admin_user_id"]==user["id"] or user.get("role")=="admin"
            freeze_due(c,sid)
            r=scoped_round(c,sid,rid)
            team=one(c,"SELECT * FROM league_teams WHERE id=:t AND season_id=:s",t=tid,s=sid)
            if not team:
                fail("Squadra non trovata.",404)
            if team["user_id"]!=user["id"] and not administrator and not r["locked_at"]:
                fail("La formazione avversaria sarà visibile dopo la scadenza.",403)
            players=(r["roster_snapshot"] or {}).get(tid,rosters(c,sid,tid))
            lineup=one(c,"SELECT * FROM league_lineups WHERE round_id=:r AND team_id=:t",r=rid,t=tid)
            result=one(c,"SELECT * FROM league_results WHERE round_id=:r AND team_id=:t",r=rid,t=tid)
            r.pop("roster_snapshot",None)
        from app.services.managed_league_insights import enrich_roster
        from app.services.managed_league_provisional import partial
        players=enrich_roster(players,s["season"],r["real_round"],r["rules"])
        return {"round":r,"team":team,"players":players,"lineup":lineup,"result":result,
            "partial":partial(lineup,players) if not result else None,
            "admin_edit":administrator and team["user_id"]!=user["id"],
            "can_edit":(administrator or team["user_id"]==user["id"]) and not r["locked_at"] and r["deadline"]>datetime.now(timezone.utc)}

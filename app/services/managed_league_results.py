
"""Official-only scoring, ordered substitutions, versioned results and standings."""
from decimal import Decimal, ROUND_HALF_UP
from datetime import timedelta
from app.normalization.team_names import same_team
from app.services.managed_league_common import *
from app.services.managed_league_lineups import freeze_due,scoped_round
from app.services.league_substitution_service import resolve_lineup,lineup_options
from app.services.league_modifier_service import modifiers

D=lambda v:Decimal(str(v))
def rounded(v):
    return float(D(v).quantize(D(".01"),rounding=ROUND_HALF_UP))

def bonus(row,role,rules):
    inputs=row.get("inputs") or {}
    fields={"gol_totali":"goal","assist_totali":"assist","ammonizioni":"yellow",
        "espulsioni_totali":"red","autogol":"own_goal","rigori_sbagliati":"penalty_missed"}
    if role=="P":
        fields.update(rigori_parati="penalty_saved",gol_subiti="goal_conceded")
    contributions={}
    for source,setting in fields.items():
        value=inputs.get(source)
        if value is None:
            fail("Contatore mancante nella pubblicazione: "+source,409)
        contributions[setting]=rounded(D(value)*D(rules[setting]))
    if role=="P" and (row.get("minutes") or 0)>=rules["clean_sheet_minutes"] and inputs.get("gol_subiti")==0:
        contributions["clean_sheet"]=rules["clean_sheet"]
    return contributions

def official_round(c,s,number,rules,deadline):
    games=fixtures(c,s,number)
    if len(games)!=10:
        fail("Calendario della giornata incompleto.",409)
    pubs=rows(c,"""SELECT DISTINCT ON(match_id) * FROM vt90_publications
        WHERE season=:s AND round_number=:n ORDER BY match_id,revision DESC""",s=s,n=number)
    bymatch={p["match_id"]:p for p in pubs}
    waiting=[]; versions={}
    for game in games:
        pub=bymatch.get(game["match_id"])
        if pub:
            game["publication"]=pub
            versions[str(game["match_id"])]=pub["revision"]
        elif rules.get("postponed_policy")=="office_after_48h" and game["status"] in {"PST","CANC","ABD"} and datetime.now(timezone.utc)>=deadline+timedelta(hours=48):
            game["office"]=True
            versions[game["external_id"]]="office_48h"
        else:
            waiting.append(game["home"]+" - "+game["away"])
    if waiting:
        fail({"message":"In attesa di validazione post-gara.","matches":waiting},409)
    return games,versions

def player_vote(player,games,rules):
    pid=str(player["player_id"])
    matches=[g for g in games if g.get("publication") and pid in g["publication"]["payload"]["players"]]
    if len(matches)>1:
        fail("Calciatore presente in più partite della stessa giornata: verifica le identità.",409)
    if matches:
        pub=matches[0]["publication"]
        from app.services.vt90_official_records import public_player
        return {**public_player(pub["payload"]["players"][pid]),"publication_revision":pub["revision"],"match_id":pub["match_id"]}
    team=player.get("player_team")
    eligible=[g for g in games if team and (same_team(team,g["home"]) or same_team(team,g["away"]))]
    if len(eligible)!=1:
        fail("Squadra reale non identificata per "+player["name"]+". Aggiorna i dati prima di calcolare.",409)
    game=eligible[0]
    if game.get("office"):
        return {"vt90":rules["postponed_vote"],"appearance":"played","office_postponed":True,
            "inputs":{k:0 for k in ("gol_totali","assist_totali","ammonizioni","espulsioni_totali","autogol","rigori_sbagliati","rigori_parati","gol_subiti")},"minutes":0}
    # The complete published match roster establishes absence from the actual fixture.
    return {"vt90":None,"appearance":"sv","sv_reason":"non_sceso_in_campo","match_id":game["match_id"]}

def score_team(lineup,roster,games,rules):
    if not lineup:
        return {"players":[],"lineup_review":[],"substitutions":[],"short_team":["Formazione non consegnata: punteggio zero."],
            "formation":"","subtotal":0,"missing_lineup":True}
    byid={p["player_id"]:p for p in roster}
    players=[]
    for pid in lineup["starters"]+lineup["bench"]:
        player=byid.get(pid)
        if not player:
            fail("Formazione incoerente con la rosa congelata.",409)
        rating=player_vote(player,games,rules)
        p={**player,**rating,"key":str(pid),"bench":pid not in lineup["starters"],"vote":rating.get("vt90"),
            "name":player["name"],"fantasy_vote":None}
        if rating["appearance"]=="played":
            p["bonus_details"]=bonus(rating,p["role"],rules)
            p["bonus_points"]=rounded(sum(D(x) for x in p["bonus_details"].values()))
            p["event_bonus_points"]=rounded(sum(max(D(x),D(0)) for x in p["bonus_details"].values()))
            p["fantasy_vote"]=rounded(D(p["vote"])+D(p["bonus_points"]))
            inputs=rating.get("inputs") or {}
            p["has_cards"]=bool(inputs.get("ammonizioni") or inputs.get("espulsioni_totali"))
            p["attack_event"]=bool(inputs.get("gol_totali") or inputs.get("assist_totali") or inputs.get("rigori_sbagliati"))
        players.append(p)
    team={"formation":lineup["formation"],"players":players,"captain_key":str(lineup["captain_id"] or ""),
        "vice_captain_key":str(lineup["vice_captain_id"] or "")}
    resolved=resolve_lineup(team,**lineup_options(rules),**({"mantra_bench_limit":14} if rules["game_mode"]=="mantra" else {}))
    if resolved["issues"]:
        fail({"message":"Formazione da verificare.","issues":resolved["issues"]},409)
    for p in resolved["players"]:
        if p.get("fantasy_vote") is None:
            fail("Fantavoto ufficiale incompleto per "+p["name"],409)
        if p.get("mantra_penalty"):
            p["fantasy_vote"]=rounded(D(p["fantasy_vote"])-D(p["mantra_penalty"]))
    total=sum((D(p["fantasy_vote"]) for p in resolved["players"]),D(0))
    return {**team,**resolved,"lineup_review":players,"subtotal":rounded(total)}

def goal_count(points,rules):
    return 0 if D(points)<D(rules["first_goal"]) else 1+int((D(points)-D(rules["first_goal"]))//D(rules["goal_interval"]))

def calculate(c,lid,sid,rid,user,recalculate=False):
    league,s=season(c,lid,sid,user,admin=True,lock=True)
    freeze_due(c,sid)
    r=scoped_round(c,sid,rid,True)
    if not r["locked_at"]:
        fail("La giornata non è ancora iniziata.",409)
    from app.services.managed_league_readiness import require_calculable
    require_calculable(c,s["season"],r["real_round"],r["rules"],r["deadline"])
    games,versions=official_round(c,s["season"],r["real_round"],r["rules"],r["deadline"])
    teams=rows(c,"SELECT * FROM league_teams WHERE season_id=:s ORDER BY id",s=sid)
    lineups={l["team_id"]:l for l in rows(c,"SELECT * FROM league_lineups WHERE round_id=:r",r=rid)}
    fp=fingerprint({"publications":versions,"lineups":lineups,"rules":r["rules"],"rosters":r["roster_snapshot"]})
    if r["calculation_fingerprint"]==fp:
        return {"calculated":True,"unchanged":True,"revision":r["calculation_revision"]}
    if r["calculated_at"] and not recalculate:
        return {"calculated":True,"needs_recalculation":True,"revision":r["calculation_revision"]}
    results={}
    for team in teams:
        tid=team["id"]
        results[tid]=score_team(lineups.get(tid),(r["roster_snapshot"] or {}).get(tid,[]),games,r["rules"])
    matches=rows(c,"SELECT * FROM league_matches WHERE round_id=:r ORDER BY id",r=rid)
    paired=set()
    empty={"players":[],"lineup_review":[],"formation":""}
    def apply(tid,mod,home=0):
        result=results[tid]
        if mod["issues"]:
            fail({"message":"Modificatori da verificare.","issues":mod["issues"]},409)
        result["modifier_details"]=mod["items"]
        result["modifier_points"]=rounded(mod["points"])
        # A missing lineup always stays at zero, including home advantage.
        result["points"]=0 if result.get("missing_lineup") else rounded(D(result["subtotal"])+mod["points"]+D(home))
        result["goals"]=goal_count(result["points"],r["rules"])
    for match in matches:
        h,a=match["home_team_id"],match["away_team_id"]
        # A bye grants no match points and no home advantage.
        match_rules=r["rules"]
        if not a:
            from copy import deepcopy
            match_rules=deepcopy(match_rules)
            match_rules["modifiers"]["midfield"]["enabled"]=False
            for mod in match_rules["modifiers"].values():
                if isinstance(mod,dict) and mod.get("target")=="opponent":
                    mod["enabled"]=False
        mods=modifiers({"home":results[h],"away":results[a] if a else empty},match_rules,"vote")
        apply(h,mods["home"],r["rules"]["home_advantage"] if a else 0)
        paired.add(h)
        if a:
            apply(a,mods["away"]);paired.add(a)
        run(c,"""UPDATE league_matches SET home_points=:hp,away_points=:ap,home_goals=:hg,away_goals=:ag,is_calculated=true WHERE id=:i""",
            hp=results[h]["points"],ap=results[a]["points"] if a else None,hg=results[h]["goals"],ag=results[a]["goals"] if a else None,i=match["id"])
    for tid,result in results.items():
        if tid not in paired:
            mods=modifiers({"home":result,"away":empty},r["rules"],"vote")
            apply(tid,mods["home"])
        run(c,"""INSERT INTO league_results(round_id,team_id,points,goals,detail,publication_versions)
            VALUES(:r,:t,:p,:g,CAST(:j AS jsonb),CAST(:v AS jsonb)) ON CONFLICT(round_id,team_id)
            DO UPDATE SET points=EXCLUDED.points,goals=EXCLUDED.goals,detail=EXCLUDED.detail,publication_versions=EXCLUDED.publication_versions""",
            r=rid,t=tid,p=result["points"],g=result["goals"],j=dump(result),v=dump(versions))
    rev=r["calculation_revision"]+1
    run(c,"INSERT INTO league_result_history(round_id,revision,payload,fingerprint,actor_id) VALUES(:r,:v,CAST(:j AS jsonb),:f,:u)",
        r=rid,v=rev,j=dump({"results":results,"publications":versions,"rules":r["rules"]}),f=fp,u=user["id"])
    run(c,"UPDATE league_rounds SET calculated_at=now(),calculation_revision=:v,calculation_fingerprint=:f WHERE id=:r",v=rev,f=fp,r=rid)
    return {"calculated":True,"revision":rev,"teams":len(results)}

def standings(c,cpid):
    cp=one(c,"SELECT * FROM league_competitions WHERE id=:i",i=cpid)
    teams=rows(c,"SELECT id,team_name FROM league_teams WHERE season_id=:s",s=cp["season_id"])
    table={t["id"]:{**t,"points":0,"played":0,"won":0,"drawn":0,"lost":0,"gf":0,"ga":0,"total":0} for t in teams}
    scores=rows(c,"""SELECT res.team_id,res.points FROM league_results res JOIN league_rounds r ON r.id=res.round_id WHERE r.competition_id=:i""",i=cpid)
    for score in scores:
        table[score["team_id"]]["total"]+=float(score["points"])
        if cp["type"]=="PUNTI_TOTALI":
            table[score["team_id"]]["played"]+=1
    matches=rows(c,"""SELECT m.*,r.rules FROM league_matches m JOIN league_rounds r ON r.id=m.round_id
        WHERE r.competition_id=:i AND m.is_calculated AND m.away_team_id IS NOT NULL""",i=cpid)
    for match in matches:
        for home in (True,False):
            tid=match["home_team_id"] if home else match["away_team_id"]
            gf=match["home_goals"] if home else match["away_goals"]
            ga=match["away_goals"] if home else match["home_goals"]
            item=table[tid];outcome="won" if gf>ga else "drawn" if gf==ga else "lost"
            item["played"]+=1;item[outcome]+=1;item["gf"]+=gf;item["ga"]+=ga
            item["points"]+=match["rules"][{"won":"win_points","drawn":"draw_points","lost":"loss_points"}[outcome]]
    for t in table.values():
        t["gd"]=t["gf"]-t["ga"];t["total"]=rounded(t["total"])
    key=(lambda t:(-t["total"],t["team_name"])) if cp["type"]=="PUNTI_TOTALI" else (lambda t:(-t["points"],-t["total"],-t["gd"],-t["gf"],t["team_name"]))
    return sorted(table.values(),key=key)

def calculate_ready(season_name,number):
    """Publication-triggered calculation; revised results require an explicit commissioner recalculation."""
    with engine.connect() as c:
        pending=rows(c,"""SELECT r.id,s.id AS season_id,s.league_id,l.admin_user_id FROM league_rounds r
            JOIN league_competitions cp ON cp.id=r.competition_id JOIN league_seasons s ON s.id=cp.season_id
            JOIN leagues l ON l.id=s.league_id WHERE s.season=:s AND r.real_round=:n
            AND r.calculated_at IS NULL AND (r.rules->>'auto_calculate')::boolean""",s=season_name,n=number)
    result=[]
    for item in pending:
        try:
            with engine.begin() as c:
                out=calculate(c,item["league_id"],item["season_id"],item["id"],{"id":item["admin_user_id"],"role":"system","status":"active"})
            result.append({"round_id":item["id"],**out})
        except HTTPException as e:
            result.append({"round_id":item["id"],"waiting":e.detail})
    return result

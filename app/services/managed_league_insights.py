
"""Reuse existing predictions and IFF snapshots; never manufacture missing confidence."""
from collections import defaultdict
from app.services.managed_league_common import *

def enrich_roster(players,season_name,number,rules=None):
    if current_scope.get():
        from app.services.t90_premier_game_service import enrich_premier_roster
        return enrich_premier_roster(players,season_name,number,rules)
    ids=[p["player_id"] for p in players]
    with engine.connect() as c:
        probabilities=rows(c,"""SELECT DISTINCT ON(player_id) player_id,probability,availability_status,generated_at,confidence
            FROM starter_predictions WHERE player_id=ANY(:ids) AND season=:s AND competition_scope='club'
            ORDER BY player_id,generated_at DESC,id DESC""",ids=ids,s=season_name)
        snapshot=one(c,"""SELECT payload,created_at,data_version FROM derived_result_cache
            WHERE namespace='player-form-v2-sources' AND parameters->>'season'=:s
            AND parameters->>'window'='3' AND COALESCE(parameters->>'competitions','all')='official'
            ORDER BY created_at DESC LIMIT 1""",s=season_name)
        publications=rows(c,"""SELECT DISTINCT ON(match_id) payload FROM vt90_publications
            WHERE season=:s AND round_number<:n ORDER BY match_id,revision DESC""",s=season_name,n=number)
        current=rows(c,"""SELECT p.id,t.name AS player_team FROM players p LEFT JOIN teams t ON t.id=p.team_id WHERE p.id=ANY(:ids)""",ids=ids)
        identities=rows(c,"SELECT player_id,external_id FROM player_external_identities WHERE source='api_football' AND player_id=ANY(:ids)",ids=ids)
        games=fixtures(c,season_name,number)
        official=rows(c,"""SELECT DISTINCT ON(match_id) * FROM vt90_publications
            WHERE season=:s AND round_number=:n ORDER BY match_id,revision DESC""",s=season_name,n=number)
        from app.services.managed_league_provisional import load_votes
        provisional=load_votes(c,players,games) if rules else {}
    from app.services.player_avatar_service import PlayerAvatarService
    external={p["player_id"]:p["external_id"] for p in identities}
    probs={p["player_id"]:p for p in probabilities}
    forms={p["player_id"]:p for p in (snapshot["payload"] if snapshot and isinstance(snapshot["payload"],list) else [])}
    names={p["id"]:p["player_team"] for p in current}
    votes=defaultdict(list);officialplayers={}
    for pub in publications:
        for pid,p in pub["payload"]["players"].items():
            if p.get("vt90") is not None:
                votes[int(pid)].append(p["vt90"])
    for pub in official:
        for pid,p in pub["payload"]["players"].items():
            from app.services.vt90_official_records import public_player
            officialplayers[int(pid)]={**public_player(p),"match_id":pub["match_id"],"revision":pub["revision"]}
    from app.normalization.team_names import same_team
    result=[]
    for player in players:
        p=dict(player);pid=p["player_id"];prob=probs.get(pid);form=forms.get(pid,{})
        p["avatar"]=PlayerAvatarService.for_player(external.get(pid))
        p["photo"]=p["avatar"]["url"]
        p["player_team"]=p.get("player_team") or names.get(pid)
        game=next((g for g in games if p["player_team"] and (same_team(g["home"],p["player_team"]) or same_team(g["away"],p["player_team"]))),None)
        if pid not in officialplayers and game:
            pub=next((x for x in official if x["match_id"]==game["match_id"]),None)
            if pub:
                officialplayers[pid]={"player_id":pid,"player":p.get("name"),"vt90":None,
                    "appearance":"sv","sv_reason":"non_sceso_in_campo","match_id":game["match_id"],"revision":pub["revision"]}
        p.update(probability=prob["probability"] if prob else None,prediction_at=prob["generated_at"] if prob else None,
            prediction_confidence=prob["confidence"] if prob else None,availability=prob["availability_status"] if prob else None,
            iff=form.get("iff"),iff_at=snapshot["created_at"] if snapshot else None,
            mean_vt90=round(sum(votes[pid])/len(votes[pid]),2) if votes[pid] else None,vt90_samples=len(votes[pid]),
            opponent=(game["away"] if same_team(p["player_team"],game["home"]) else game["home"]) if game else None,
            fixture_status=game["status"] if game else None,fixture_kickoff=game["kickoff"] if game else None,
            official=officialplayers.get(pid),vote_status="VALIDATED" if pid in officialplayers else "PENDING_VALIDATION")
        probability=p["probability"]
        # Prediction probabilities are percentages in the existing model.
        p["recommendation_score"]=round((probability if probability is not None else 0)*.6+
            min(max(p["iff"] or 0,0),20)*1.5+(p["mean_vt90"] or 0)*2,3)
        result.append(p)
    if rules:
        from app.services.managed_league_provisional import enrich
        enrich(result,provisional,rules)
    return result

def recommend(players,formation,rules):
    from app.services.managed_league_lineups import validate_lineup
    from app.services.managed_league_models import Lineup
    ranked=sorted(players,key=lambda p:(-p["recommendation_score"],p["player_id"]))
    if rules["game_mode"]=="classic":
        d,c,a=map(int,formation.split("-"))
        needed={"P":1,"D":d,"C":c,"A":a}
        starters=[p["player_id"] for role,n in needed.items() for p in [x for x in ranked if x["role"]==role][:n]]
    else:
        from app.services.league_mantra_service import FORMATIONS,slot_cost,IMPOSSIBLE
        # Bounded exact subset/slot DP; maximize insight score with legal initial role allocation.
        dp={0:(0,())}
        for p in ranked:
            costs=[slot_cost(p.get("mantra_roles"),slot,formation,initial=True) for slot in FORMATIONS[formation]]
            next_dp=dict(dp)
            for mask,(score,chosen) in dp.items():
                for slot,cost in enumerate(costs):
                    if cost>=IMPOSSIBLE or cost or mask&(1<<slot):
                        continue
                    target=mask|(1<<slot);value=score+p["recommendation_score"]
                    if target not in next_dp or value>next_dp[target][0]:
                        next_dp[target]=(value,chosen+((slot,p["player_id"]),))
            dp=next_dp
        chosen=dp.get((1<<11)-1)
        if not chosen:
            fail("La rosa non copre il modulo Mantra scelto.")
        starters=[pid for _,pid in sorted(chosen[1])]
    bench=[p["player_id"] for p in ranked if p["player_id"] not in starters]
    payload=Lineup(formation=formation,starters=starters,bench=bench,captain_id=starters[0])
    validate_lineup(payload,players,rules)
    return {"formation":formation,"starters":starters,"bench":bench,
        "explanation":"Priorità alla probabilità di titolarità (60%), poi IFF e media VT90 pubblicata. I dati mancanti non sono inventati.",
        "missing_predictions":sum(p.get("probability") is None for p in players)}

"""Read-only, post-match previews. Never write results, substitutions or standings."""
from fastapi import HTTPException
from app.services.managed_league_common import rows
from app.services.managed_league_results import bonus,rounded
from app.services.vt90_service import MODEL_VERSION

NOTICE=("Voti e parziale provvisori: possono essere aggiornati dai ricalcoli delle statistiche "
        "fino al termine della giornata e alla validazione definitiva. "
        "Il parziale somma solo i fantavoti disponibili dei titolari; sostituzioni, "
        "modificatori e fattore campo saranno applicati nel calcolo definitivo.")

def load_votes(c,players,games):
    ids=[p["player_id"] for p in players]
    finished=[g["match_id"] for g in games if g.get("match_id") and g["status"] in {"FT","AET","PEN"}]
    if not ids or not finished:
        return {}
    # Only completed fixtures from this exact season/round; old saved calculations remain visible.
    data=rows(c,"""SELECT COALESCE((v.context->>'player_id')::int,a.player_id) AS player_id,
        a.match_id,a.minutes,v.vt90,
        jsonb_build_object(
            'gol_totali',v.input_data->'gol_totali','assist_totali',v.input_data->'assist_totali',
            'ammonizioni',v.input_data->'ammonizioni','espulsioni_totali',v.input_data->'espulsioni_totali',
            'autogol',v.input_data->'autogol','rigori_sbagliati',v.input_data->'rigori_sbagliati',
            'rigori_parati',v.input_data->'rigori_parati','gol_subiti',v.input_data->'gol_subiti') AS inputs,
        v.updated_at AS calculated_at,
        v.breakdown->>'motivo_sv' AS sv_reason,v.coverage
        FROM vt90_ratings v JOIN appearances a ON a.id=v.appearance_id
        WHERE a.match_id=ANY(:matches) AND a.source='api_football' AND v.model_version=:model
        AND COALESCE((v.context->>'player_id')::int,a.player_id)=ANY(:ids)
        ORDER BY v.coverage DESC,v.updated_at DESC,a.id DESC""",
        matches=finished,ids=ids,model=MODEL_VERSION)
    grouped={}
    for row in data:
        pid=row["player_id"]
        # Conflicting fixture identities are unresolved, not an arbitrary vote.
        if pid in grouped and (grouped[pid] is None or grouped[pid]["match_id"]!=row["match_id"]):
            grouped[pid]=None
        elif pid not in grouped:
            grouped[pid]=row
    return {pid:{k:v for k,v in row.items() if k!="coverage"} for pid,row in grouped.items() if row}

def fantasy(row,role,rules):
    result={**row}
    if row.get("vt90") is None:
        return result
    try:
        details=bonus(row,role,rules)
    except HTTPException as error:
        if error.status_code!=409:
            raise
        result.update(fantasy_vote=None,fantasy_pending=True,
                      fantasy_message="Bonus/malus incompleti: fantavoto in attesa di aggiornamento.")
    else:
        result.update(bonus_details=details,fantasy_vote=rounded(row["vt90"]+sum(details.values())),
                      fantasy_pending=False)
    return result

def enrich(players,votes,rules):
    for p in players:
        if p.get("official"):
            p["official"]=fantasy(p["official"],p["role"],rules)
        elif p["player_id"] in votes:
            row=fantasy(votes[p["player_id"]],p["role"],rules)
            row["provisional"]=True
            # A missing computed rating is not automatically an S.V.
            row["appearance"]="played" if row.get("vt90") is not None else "sv" if row.get("sv_reason") else "pending"
            p["provisional"]=row
            p["vote_status"]="PROVISIONAL"
    return players

def partial(lineup,players):
    if not lineup:
        return None
    profiles={p["player_id"]:p for p in players}
    counted=[];waiting=[];sv=[]
    for pid in lineup["starters"]:
        p=profiles.get(pid,{})
        row=p.get("official") or p.get("provisional") or {}
        if row.get("fantasy_vote") is not None:
            counted.append((pid,row["fantasy_vote"]))
        elif row.get("appearance")=="sv":
            sv.append(pid)
        else:
            waiting.append(pid)
    times=[str(r["calculated_at"]) for p in players for r in [p.get("provisional") or {}] if r.get("calculated_at")]
    return {"points":rounded(sum(v for _,v in counted)) if counted else None,
            "counted":len(counted),"total":len(lineup["starters"]),
            "counted_player_ids":[pid for pid,_ in counted],
            "waiting_player_ids":waiting,"sv_player_ids":sv,
            "calculated_at":max(times,default=None),"notice":NOTICE,"provisional":True}

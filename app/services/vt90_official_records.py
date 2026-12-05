
"""Adapt immutable publications to the existing public vote table and export schema."""
from app.services.managed_league_common import rows
from app.services.vt90_policy import single_rating

def public_player(player):
    from app.services.vt90_manual_event_service import public_rating
    row={**player,"inputs":player.get("inputs") or {},"breakdown":player.get("breakdown") or {}}
    raw=row["breakdown"].get("delta_manuale")
    row=public_rating(row)
    if isinstance(raw,(int,float)):
        row["published_adjustment_total"]=raw
    row["input_data"]=row["inputs"]
    return row

def official_records(season,engine):
    with engine.connect() as c:
        publications=rows(c,"""SELECT DISTINCT ON(match_id) * FROM vt90_publications
            WHERE season=:s ORDER BY match_id,revision DESC""",s=season)
    result=[]
    positions={"PORTIERE":"goalkeeper","DIFENSORE":"defender","CENTROCAMPISTA":"midfielder","ATTACCANTE":"forward"}
    for pub in publications:
        for private in pub["payload"]["players"].values():
            p=public_player(private)
            inputs=p.get("inputs") or {};context=p.get("context") or {};match=pub["payload"].get("match") or {}
            role=inputs.get("ruolo");vt90=p.get("vt90");delta=(p.get("fantasy_breakdown") or {}).get("delta")
            fv=vt90+delta if vt90 is not None and delta is not None else None
            result.append(single_rating({**p,"match_id":pub["match_id"],"round":pub["round_number"],
                "team":context.get("team"),"role":role,"position":positions.get(role),"inputs":inputs,
                "vt90":vt90,"vt90_calibrated":vt90,"fvt90":fv,"fvt90_calibrated":fv,
                "classic_role":p.get("classic_role") or {"PORTIERE":"P","DIFENSORE":"D","CENTROCAMPISTA":"C","ATTACCANTE":"A"}.get(role),
                "date":match.get("date"),"home_team":match.get("home_team"),"away_team":match.get("away_team"),
                "minutes":p.get("minutes"),"played":p.get("played"),"coverage":p.get("coverage") or 0,
                "listone_id":p.get("listone_id"),"listone_name":p.get("listone_name"),"team_code":p.get("team_code"),
                "is_stale":False,"calculated_at":pub["published_at"].isoformat(),"publication_revision":pub["revision"],
                "publication_status":"VALIDATED","league_id":135}))
    return result

"""Listone catalogue helpers and commissioner credit corrections.

Legacy exclusive-league market endpoints are closed; listone transfers live in
league_listone_service and enforce their own budget, quota and fixture windows.
"""
from app.services.managed_league_common import *

def listed_players(c,sid,season_name,include_owned=False):
    quoted=rows(c,"""SELECT DISTINCT ON(q.player_id) q.player_id,p.name,q.classic_role AS role,
        q.mantra_roles,q.classic_current,q.mantra_current,q.id AS quote_id,q.team_code,q.captured_at
        FROM fantacalcio_quotation_snapshots q JOIN fantacalcio_import_runs ir ON ir.id=q.run_id
        JOIN players p ON p.id=q.player_id
        WHERE ir.season=:s AND q.player_id IS NOT NULL AND p.status='ACTIVE'
        AND (:shared OR NOT EXISTS(SELECT 1 FROM league_rosters r WHERE r.season_id=:sid AND r.player_id=q.player_id AND r.released_at IS NULL))
        ORDER BY q.player_id,q.captured_at DESC,q.id DESC""",s=season_name,sid=sid,shared=include_owned)
    candidates=catalogue(season_name)
    canonical={source:p["player_id"] for p in candidates for source in [p["player_id"],*p.get("source_ids",[])]}
    profiles={p["player_id"]:p for p in candidates}
    owned={p["player_id"] for p in rosters(c,sid)}
    result={}
    for q in sorted(quoted,key=lambda q:(q["captured_at"],q["quote_id"]),reverse=True):
        pid=canonical.get(q["player_id"],q["player_id"])
        if (pid in owned and not include_owned) or pid in result or pid not in profiles:
            continue
        p=profiles[pid]
        result[pid]={**q,"player_id":pid,"name":p["player"],"role":str(p["classic_role"]).upper(),
            "mantra_roles":p.get("mantra_roles") or q["mantra_roles"]}
    return list(result.values())


def market_unavailable(lid,sid,user):
    with engine.connect() as c:
        season(c,lid,sid,user)
    fail("Il mercato è disponibile solo nelle leghe a listone, dalla gestione rosa e cambi.",409)

class ManagedLeagueMarket:
    @staticmethod
    def free_agents(lid,sid,user):
        return market_unavailable(lid,sid,user)

    @staticmethod
    def replace(lid,sid,user,tid,outgoing_id,incoming_id,quote_id,request_key):
        return market_unavailable(lid,sid,user)

    @staticmethod
    def propose(lid,sid,tid,user,proposal):
        return market_unavailable(lid,sid,user)

    @staticmethod
    def resolve(lid,sid,key,user,action):
        return market_unavailable(lid,sid,user)

    @staticmethod
    def adjust_credits(lid,sid,tid,user,amount,reason):
        with engine.begin() as c:
            season(c,lid,sid,user,admin=True,lock=True)
            own_team(c,sid,tid,user,commissioner=True)
            movement=log(c,sid,user,"MODIFICA_ADMIN","Rettifica crediti: "+reason,{"team_id":tid,"amount":amount})
            return {"credits":credit(c,tid,amount,movement)}

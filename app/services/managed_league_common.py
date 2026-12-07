
"""Shared transaction and integrity helpers; all IDs are scoped to a league season."""
import hashlib
import json
import secrets
from collections import Counter
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.t90_league_scope import LeagueEngine,current_scope,competition_id
engine=LeagueEngine(default_engine)
from app.services.managed_league_models import LeagueSettings

def uid():
    return secrets.token_urlsafe(18)

def dump(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=True,default=str)

def fingerprint(value):
    return hashlib.sha256(dump(value).encode()).hexdigest()

def rows(c,sql,**params):
    return [dict(r) for r in c.execute(text(sql),params).mappings()]

def one(c,sql,**params):
    found=rows(c,sql,**params)
    return found[0] if found else None

def run(c,sql,**params):
    return c.execute(text(sql),params)

def fail(message,code=422):
    raise HTTPException(code,message)

def member(c,lid,user,admin=False):
    if not user or not user.get("id") or user.get("status","active")!="active":
        fail("Accedi con un account attivo.",401)
    league=one(c,"SELECT * FROM leagues WHERE id=:id",id=lid)
    membership=one(c,"SELECT role FROM league_members WHERE league_id=:id AND user_id=:u",id=lid,u=user["id"])
    if not league or (not membership and user.get("role")!="admin"):
        fail("Lega non trovata.",404)
    if admin and league["admin_user_id"]!=user["id"] and user.get("role")!="admin":
        fail("Operazione riservata all'amministratore della lega.",403)
    return league

def season(c,lid,sid,user,admin=False,lock=False):
    league=member(c,lid,user,admin)
    if lock:
        run(c,"SELECT pg_advisory_xact_lock(hashtextextended(:key,0))",key="managed-league:"+sid)
    s=one(c,"SELECT * FROM league_seasons WHERE id=:s AND league_id=:l"+(" FOR UPDATE" if lock else ""),s=sid,l=lid)
    if not s:
        fail("Stagione della lega non trovata.",404)
    return league,s

def own_team(c,sid,tid,user,commissioner=False):
    t=one(c,"SELECT * FROM league_teams WHERE id=:t AND season_id=:s",t=tid,s=sid)
    if not t:
        fail("Squadra non trovata.",404)
    if not commissioner and t["user_id"]!=user["id"]:
        fail("Puoi gestire soltanto la tua squadra.",403)
    return t

def rosters(c,sid,tid=None):
    return rows(c,"""SELECT r.*,p.name,t.name AS player_team FROM league_rosters r JOIN players p ON p.id=r.player_id LEFT JOIN teams t ON t.id=p.team_id
        WHERE r.season_id=:s AND r.released_at IS NULL AND (:t IS NULL OR r.team_id=:t)
        ORDER BY r.team_id,r.id""",s=sid,t=tid)

def validate_roster(players,mode="classic"):
    if len(players)!=25 or len({p["player_id"] for p in players})!=25:
        fail("Ogni rosa deve avere esattamente 25 calciatori distinti.")
    counts=Counter(p["role"] for p in players)
    if counts["P"]!=3 or (mode=="classic" and counts!=Counter({"P":3,"D":8,"C":8,"A":6})):
        fail("La rosa richiede 3 portieri e, in Classic, 8 difensori, 8 centrocampisti e 6 attaccanti.")
    if mode=="mantra" and any(not p.get("mantra_roles") for p in players):
        fail("Completa i ruoli Mantra di tutti i calciatori.")

def catalogue(season_name):
    if current_scope.get():
        from app.services.t90_premier_game_service import premier_catalogue
        return premier_catalogue(season_name)
    from app.services.league_player_matcher import round_catalogue
    candidates,_=round_catalogue(season_name,1)
    return candidates

def fixtures(c,season_name,number=None):
    import re
    data=rows(c,"""SELECT DISTINCT ON (payload->'fixture'->>'id')
        local_match_id,payload FROM api_football_datasets
        WHERE season=:s AND league_id=:competition AND kind='fixture'
        ORDER BY payload->'fixture'->>'id',imported_at DESC,id DESC""",s=season_name,competition=competition_id())
    found=[]
    for d in data:
        p=d["payload"]; f=p.get("fixture") or {}
        match=re.search(r"(\d+)$",str((p.get("league") or {}).get("round") or ""))
        if not match or not 1<=int(match[1])<=38 or (number is not None and int(match[1])!=number):
            continue
        try:
            date=datetime.fromisoformat(f["date"].replace("Z","+00:00"))
            if date.tzinfo is None:
                date=date.replace(tzinfo=timezone.utc)
        except (KeyError,ValueError,TypeError):
            continue
        found.append({"external_id":str(f["id"]),"match_id":d["local_match_id"],"round":int(match[1]),
            "kickoff":date,"status":str((f.get("status") or {}).get("short") or "").upper(),
            "home":(p.get("teams") or {}).get("home",{}).get("name"),
            "away":(p.get("teams") or {}).get("away",{}).get("name"),
            "home_id":(p.get("teams") or {}).get("home",{}).get("id"),
            "away_id":(p.get("teams") or {}).get("away",{}).get("id"),"score":p.get("goals")})
    return sorted(found,key=lambda f:(f["round"],f["kickoff"],f["external_id"]))

def log(c,sid,user,action,description,details):
    return run(c,"""INSERT INTO league_market_logs(season_id,actor_id,action_type,description,details)
        VALUES(:s,:u,:a,:d,CAST(:j AS jsonb)) RETURNING id""",
        s=sid,u=(user or {}).get("id"),a=action,d=description,j=dump(details)).scalar_one()

def credit(c,team,amount,movement):
    balance=run(c,"UPDATE league_teams SET credits=credits+:a WHERE id=:t AND credits+:a>=0 RETURNING credits",a=amount,t=team).scalar()
    if balance is None:
        fail("Crediti insufficienti.",409)
    run(c,"INSERT INTO league_credit_ledger(team_id,movement_id,amount,balance_after) VALUES(:t,:m,:a,:b)",t=team,m=movement,a=amount,b=balance)
    return balance

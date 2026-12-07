"""League calculation opens after Tuesday's complete refresh and official publication."""
from datetime import timedelta
from zoneinfo import ZoneInfo
from app.services.managed_league_common import *

ROME=ZoneInfo("Europe/Rome")
FINAL={"FT","AET","PEN","AWD","WO"}
POSTPONED={"PST","CANC","ABD"}
REQUIRED={"api_football","sofascore","diretta","fantacalcio","vt90"}
def utc_now():
    return datetime.now(timezone.utc)

def calculation_statuses(c,season_name,numbers,now=None):
    numbers=list(numbers)
    if current_scope.get():
        return {n:{"can_calculate":False,"current":False,"release_at":None,"updated_at":None,
                   "reason":"In attesa della revisione e pubblicazione ufficiale dei VT90 Premier."} for n in numbers}
    if not numbers:return {}
    now=now or utc_now()
    games=fixtures(c,season_name)
    grouped={}
    for game in games:grouped.setdefault(game["round"],[]).append(game)
    started=[(min(f["kickoff"] for f in group),n) for n,group in grouped.items() if min(f["kickoff"] for f in group)<=now]
    current=max(started)[1] if started else None
    workflows=rows(c,"SELECT id,status,config,stages,started_at,finished_at FROM import_workflow_runs WHERE season=:s ORDER BY started_at DESC LIMIT 200",s=season_name)
    publications=rows(c,"SELECT DISTINCT ON(round_number,match_id) round_number,match_id,revision,published_at,source_fingerprint FROM vt90_publications WHERE season=:s ORDER BY round_number,match_id,revision DESC",s=season_name)
    result={}
    for n in numbers:
        group=grouped.get(n,[])
        state={"can_calculate":False,"current":n==current,"release_at":None,"updated_at":None}
        def waiting(reason):
            result[n]={**state,"reason":reason}
        if n!=current:
            waiting("Calcolo disponibile solo per la giornata in corso.")
            continue
        if len(group)!=10:
            waiting("Calendario della giornata incompleto.")
            continue
        played=[f for f in group if f["status"] not in POSTPONED]
        if not played or any(f["status"] not in FINAL for f in played):
            waiting("In attesa della conclusione dell’ultima partita.")
            continue
        last=max(f["kickoff"] for f in played).astimezone(ROME)
        release=(last+timedelta(days=(1-last.weekday())%7)).replace(hour=0,minute=0,second=0,microsecond=0)
        state["release_at"]=release
        if now<release:
            waiting("Calcolo disponibile dopo l’aggiornamento completo del martedì.")
            continue
        relevant=[w for w in workflows if w["started_at"]>=release and
            {"api_football","sofascore","diretta","fantacalcio"}<=set((w["config"] or {}).get("sources",[]))]
        workflow=relevant[0] if relevant else None
        if not workflow:
            waiting("In attesa dell’aggiornamento completo del martedì.")
            continue
        stages={s.get("source"):s for s in workflow["stages"] or []}
        limited=any((workflow["config"] or {}).get(k) for k in ("team_limit","player_limit"))
        if workflow["status"]!="completed" or not workflow["finished_at"] or workflow["finished_at"]>now or limited or any(stages.get(k,{}).get("status")!="completed" for k in REQUIRED):
            waiting("L’ultimo aggiornamento completo non è terminato correttamente.")
            continue
        state["updated_at"]=workflow["finished_at"]
        if workflow["started_at"]<max(f["kickoff"] for f in played):
            waiting("L’aggiornamento deve essere successivo all’ultima partita.")
            continue
        sofa=stages["sofascore"].get("result") or {}
        if sofa.get("rounds") is not None and n not in sofa["rounds"]:
            waiting("L’aggiornamento non comprende questa giornata.")
            continue
        observations=rows(c,"""SELECT DISTINCT ON(payload->'fixture'->>'id') imported_at
            FROM api_football_datasets WHERE season=:s AND league_id=135 AND kind='fixture'
            AND payload->'fixture'->>'id'=ANY(:ids)
            ORDER BY payload->'fixture'->>'id',imported_at DESC,id DESC""",s=season_name,ids=[f["external_id"] for f in played])
        if any(o["imported_at"]>workflow["finished_at"] for o in observations):
            waiting("Nuovi dati partita: è necessario completare nuovamente l’aggiornamento.")
            continue
        if any(w["status"] in {"queued","running"} for w in workflows):
            waiting("Aggiornamento dei dati in corso.")
            continue
        pubs={p["match_id"]:p for p in publications if p["round_number"]==n}
        valid=True
        for f in played:
            pub=pubs.get(f["match_id"])
            if not pub:
                valid=False;break
            if pub["published_at"]<workflow["finished_at"]:
                # An unchanged publication remains official after a refresh; no
                # artificial revision is needed just to move its timestamp.
                from app.services.vt90_publication_service import fixture_preview
                preview=fixture_preview(c,season_name,f["match_id"])
                if not preview["ready"] or preview["fingerprint"]!=pub["source_fingerprint"]:
                    valid=False;break
        if not valid:
            waiting("In attesa dei voti VT90 validati dopo l’aggiornamento completo.")
            continue
        state["postponed_unpublished"]=sum(f["status"] in POSTPONED and f["match_id"] not in pubs for f in group)
        state.update(can_calculate=True,reason="Dati aggiornati e voti VT90 validati.")
        result[n]=state
    return result

def round_status(state,rules,deadline,now=None):
    state=dict(state)
    if state["can_calculate"] and state.get("postponed_unpublished"):
        allowed=rules.get("postponed_policy")=="office_after_48h" and (now or utc_now())>=deadline+timedelta(hours=48)
        if not allowed:
            state.update(can_calculate=False,reason="In attesa dei recuperi e dei relativi voti VT90 validati.")
    return state

def require_calculable(c,season_name,number,rules=None,deadline=None):
    state=calculation_statuses(c,season_name,[number])[number]
    state=round_status(state,rules or {},deadline or utc_now())
    if not state["can_calculate"]:
        fail(state["reason"],409)
    return state

"""Server-side listone transfer windows; postponed fixtures never lock recoveries."""
from datetime import timedelta
from app.services.managed_league_common import *

FINISHED={"FT","AET","PEN","AWD","WO"}
EXCLUDED={"PST","CANC","ABD"}
def utc_now():
    return datetime.now(timezone.utc)

def market_window(c,season_name,hours=12,now=None):
    run(c,"SELECT pg_advisory_xact_lock(hashtextextended(:k,0))",k="listone-window:"+season_name)
    now=now or utc_now()
    games=fixtures(c,season_name)
    if not games:
        return {"open":False,"reason":"Calendario Serie A non disponibile: aggiorna le partite.","round":None,"reopens_at":None}
    # Imported-at is later than the final whistle, so 12 hours from this timestamp
    # cannot reopen early when the provider supplies no actual final-whistle time.
    observations={r["external_id"]:r["imported_at"] for r in rows(c,"""SELECT DISTINCT ON(payload->'fixture'->>'id')
        payload->'fixture'->>'id' AS external_id,imported_at FROM api_football_datasets
        WHERE season=:s AND league_id=:competition AND kind='fixture'
        ORDER BY payload->'fixture'->>'id',imported_at DESC,id DESC""",s=season_name,competition=competition_id())}
    for f in games:
        final=f["status"] in FINISHED
        observed=observations.get(f["external_id"],now) if final else None
        run(c,"""INSERT INTO league_listone_fixture_windows(season,external_id,real_round,lock_at,finished_at,excluded)
            VALUES(:s,:id,:r,:d,:end,:excluded)
            ON CONFLICT(season,external_id) DO UPDATE SET
             lock_at=CASE WHEN league_listone_fixture_windows.lock_at<=:now
               THEN LEAST(league_listone_fixture_windows.lock_at,EXCLUDED.lock_at) ELSE EXCLUDED.lock_at END,
             finished_at=CASE WHEN :final THEN COALESCE(league_listone_fixture_windows.finished_at,EXCLUDED.finished_at) ELSE NULL END,
             excluded=league_listone_fixture_windows.excluded OR EXCLUDED.excluded""",
            s=season_name,id=f["external_id"],r=f["round"],d=f["kickoff"]-timedelta(minutes=5),
            end=observed,excluded=f["status"] in EXCLUDED,final=final,now=now)
    saved={r["external_id"]:r for r in rows(c,"SELECT * FROM league_listone_fixture_windows WHERE season=:s",s=season_name)}
    groups={}
    for f in games:
        groups.setdefault(f["round"],[]).append(saved[f["external_id"]])
    future=[];blocked=[];past=[]
    for number,group in sorted(groups.items()):
        normal=[f for f in group if not f["excluded"]]
        if not normal:
            past.append(number)
            continue
        start=min(f["lock_at"] for f in normal)
        if start>now:
            future.append((start,number))
            continue
        ends=[f["finished_at"] for f in normal]
        end=max(ends)+timedelta(hours=hours) if all(ends) and len(group)==10 else None
        if end is None or now<end:
            blocked.append({"round":number,"reopens_at":end,"lock_at":start,
                "reason":"Attendi la conclusione delle partite e "+str(hours)+" ore di pausa." if end is None
                 else "Cambi bloccati fino a "+end.isoformat()+"."})
        else:
            past.append(number)
    target=min(future)[1] if future else min(39,max(past,default=0)+1)
    if blocked:
        latest=max((b["reopens_at"] for b in blocked if b["reopens_at"]),default=None)
        return {"open":False,"round":target,"reopens_at":latest if all(b["reopens_at"] for b in blocked) else None,
            "blocked_rounds":[b["round"] for b in blocked],"reason":blocked[0]["reason"],
            "locks_at":min(future)[0] if future else None}
    return {"open":True,"round":target,"reopens_at":None,"locks_at":min(future)[0] if future else None,
        "reason":"Cambi aperti. Le partite rinviate non prolungano il blocco."}

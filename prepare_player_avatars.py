"""Prepare a resumable local avatar catalogue and photo references; no image API calls."""
import argparse
import fcntl
from concurrent.futures import ThreadPoolExecutor,as_completed
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import time
from urllib.request import Request,urlopen
from PIL import Image
from sqlalchemy import text
from app.database.connection import engine
from app.services.roster_identity_service import RosterIdentityService
from app.services.player_name_service import PlayerNameService

RUNTIME=Path("data/runtime/player_avatars")
CATALOGUE=RUNTIME/"catalogue.json"
ASSETS=Path("app/web/static/player_avatars")
PALETTES={489:("#b72432","#151b23"),497:("#8d2035","#e4a23b"),499:("#18518f","#111b29"),
          500:("#b5243e","#153b67"),490:("#a3213b","#17395c"),895:("#174ba0","#e8e8e3"),
          502:("#654095","#654095"),512:("#f2cf49","#2965a3"),495:("#b32937","#193a67"),
          505:("#1763a2","#101a2a"),496:("#ededec","#161d26"),487:("#7dc2e1","#e7edf1"),
          867:("#e9bd40","#b22b3c"),1579:("#ca2d3a","#eee9df"),492:("#32a9d4","#32a9d4"),
          523:("#edd44c","#22509a"),488:("#1b825b","#17242c"),503:("#81293b","#81293b"),
          494:("#ecebe6","#1b222c"),517:("#233b35","#e98736")}


def save(catalogue):
    RUNTIME.mkdir(parents=True,exist_ok=True)
    temporary=CATALOGUE.with_suffix(".tmp")
    temporary.write_text(json.dumps(catalogue,ensure_ascii=False,indent=2))
    temporary.replace(CATALOGUE)


def _inventory_unlocked():
    roster={}
    for priority,season in enumerate(("2026-2027","2025-2026")):
        latest={}
        for squad in RosterIdentityService().load(season):
            latest.setdefault(squad["team"]["id"],squad)
        for squad in latest.values():
            for member in squad["members"].values():
                key=str(member["api_player_id"])
                roster.setdefault(key,{"name":member["name"],"team":squad["team"]["name"],
                    "team_id":squad["team"]["id"],"priority":priority})
    with engine.connect() as c:
        rows=c.execute(text("""SELECT DISTINCT ON(d.external_player_id)
            d.external_player_id,d.local_player_id,d.payload,p.name,t.name AS team
            FROM api_football_datasets d LEFT JOIN players p ON p.id=d.local_player_id
            LEFT JOIN teams t ON t.id=p.team_id
            WHERE d.kind='player_profile' AND d.external_player_id IS NOT NULL
            ORDER BY d.external_player_id,d.imported_at DESC,d.id DESC""")).mappings().all()
    old=json.loads(CATALOGUE.read_text()) if CATALOGUE.exists() else {}
    entries=[]
    for row in rows:
        key=str(row["external_player_id"]);profile=row["payload"];context=roster.get(key,{})
        name=PlayerNameService.choose(context.get("name") or row["name"] or profile.get("name") or key,profile,key)
        colors=PALETTES.get(context.get("team_id"),("#1d506e","#243a54"))
        previous=next((r for r in old.get("players",[]) if r["api_id"]==key),{})
        entry={**previous,"api_id":key,"player_id":row["local_player_id"],"name":name,
               "team":context.get("team") or row["team"],"priority":context.get("priority",2),
               "shirt_colors":colors,"photo_url":profile.get("photo"),"reference":str(RUNTIME/"references"/(key+".png"))}
        if str(profile.get("id") or key)!=key:
            entry["reference_status"]="identity_conflict"
        if (ASSETS/"cartoon-v2"/(key+".png")).exists() or (ASSETS/(key+".png")).exists():
            entry["avatar_status"]="ready"
        else:
            entry["avatar_status"]="pending"
        entries.append(entry)
    result={"style":old.get("style","editorial-avatar-v1-approved"),"players":sorted(entries,key=lambda r:(r["priority"],r["team"] or "",r["name"])),
            "seasons":["2026-2027","2025-2026"],"method":"built-in image_gen, one original illustration per available reference"}
    save(result)
    return result



def inventory():
    RUNTIME.mkdir(parents=True,exist_ok=True)
    with (RUNTIME/"install.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return _inventory_unlocked()


def save_reference_updates(updates):
    with (RUNTIME/"install.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        catalogue=json.loads(CATALOGUE.read_text())
        for entry in catalogue["players"]:
            if entry["api_id"] in updates:
                entry.update(updates[entry["api_id"]])
        save(catalogue)


def fetch(entry,placeholder_hash):
    key=entry["api_id"];path=Path(entry["reference"])
    if entry.get("reference_status")=="identity_conflict":return key,{"reference_status":"identity_conflict"}
    if not entry.get("photo_url"):return key,{"reference_status":"missing"}
    try:
        # Fixed public provider host and numeric ID; no arbitrary URLs or credentials.
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():data=path.read_bytes()
        else:
            request=Request("https://media.api-sports.io/football/players/"+key+".png",headers={"User-Agent":"Mozilla/5.0"})
            with urlopen(request,timeout=20) as response:data=response.read(2*1024*1024+1)
            if len(data)>2*1024*1024:raise ValueError("Reference too large")
            with Image.open(BytesIO(data)) as image:image.verify()
            path.write_bytes(data)
            time.sleep(.15)
        digest=sha256(data).hexdigest()
        return key,{"reference_status":"placeholder" if digest==placeholder_hash else "available","reference_hash":digest}
    except Exception as error:
        return key,{"reference_status":"failed","error":type(error).__name__}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--priority",type=int,choices=[0,1,2],default=1)
    parser.add_argument("--limit",type=int)
    args=parser.parse_args()
    catalogue=inventory()
    if args.fetch:
        placeholder=Path("data/runtime/avatar_references/598615.png")
        placeholder_hash=sha256(placeholder.read_bytes()).hexdigest() if placeholder.exists() else ""
        entries=[r for r in catalogue["players"] if r["priority"]<=args.priority]
        if args.limit:entries=entries[:args.limit]
        pending_updates={}
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs=[pool.submit(fetch,r,placeholder_hash) for r in entries]
            for count,job in enumerate(as_completed(jobs),1):
                key,values=job.result();pending_updates[key]=values
                if count%20==0 or count==len(jobs):
                    save_reference_updates(pending_updates);pending_updates.clear();print("References",count,"/",len(jobs),flush=True)
        catalogue=json.loads(CATALOGUE.read_text())
    from collections import Counter
    print(json.dumps({"total_profiles":len(catalogue["players"]),
        "priorities":dict(Counter(r["priority"] for r in catalogue["players"])),
        "reference_status":dict(Counter(r.get("reference_status","not_fetched") for r in catalogue["players"])),
        "avatar_status":dict(Counter(r["avatar_status"] for r in catalogue["players"]))}))

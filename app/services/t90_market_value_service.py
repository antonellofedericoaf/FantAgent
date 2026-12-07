"""Dated, optional market-value snapshot. Exact name + DOB matching only."""
from collections import defaultdict, Counter
from datetime import date
from functools import lru_cache
import csv
import gzip
import math
import json
from copy import deepcopy
from pathlib import Path
from app.normalization.player_names import name_tokens

ROOT = Path(__file__).resolve().parents[2] / "data/t90_market_values"
SOURCE_URL = "https://github.com/dcaribou/transfermarkt-datasets"
SOURCE_STATUS = "Archive updates paused; published valuations stop in June 2026."


def name_key(name):
    return tuple(sorted(name_tokens(name)))


def match_market_profile(profile, aliases, candidates):
    dob = str((profile.get("birth") or {}).get("date") or "")[:10]
    if not dob:
        return None
    names = {name_key(n) for n in [profile.get("name"), " ".join(filter(None,
        [profile.get("firstname"),profile.get("lastname")])), *aliases] if n}
    matches = {r["player_id"]:r for key in names for r in candidates.get((dob,key),[])}
    return next(iter(matches.values())) if len(matches)==1 else None


@lru_cache(maxsize=4)
def snapshot(cutoff, players_mtime, valuations_mtime):
    players, names = {}, defaultdict(list)
    with gzip.open(ROOT/"players.csv.gz","rt") as f:
        for row in csv.DictReader(f):
            players[row["player_id"]] = row
            names[(row["date_of_birth"][:10],name_key(row["name"]))].append(row)
    values = {}
    with gzip.open(ROOT/"player_valuations.csv.gz","rt") as f:
        for row in csv.DictReader(f):
            when = row.get("date","")[:10]
            if not when or when>cutoff:
                continue
            try:
                amount = int(row["market_value_in_eur"])
                date.fromisoformat(when)
            except (ValueError,TypeError):
                continue
            if amount<=0:
                continue
            old = values.get(row["player_id"])
            if old is None or when>old["date"]:
                values[row["player_id"]]={"date":when,"value_eur":amount}
    return players,names,values


def _lookup_values(targets,cutoff):
    if not targets:return {}
    frozen_path=ROOT/(targets[0]["season"]+"-"+str(targets[0]["league_id"])+".json")
    frozen=json.loads(frozen_path.read_text()) if frozen_path.exists() else {"source":SOURCE_URL,"cutoff":cutoff,"values":{}}
    known={t["player_id"]:deepcopy(frozen["values"][str(t["player_id"])]) for t in targets
           if str(t["player_id"]) in frozen["values"] and frozen["values"][str(t["player_id"])] is not None}
    if all(str(t["player_id"]) in frozen["values"] for t in targets):return known
    files=[ROOT/"players.csv.gz",ROOT/"player_valuations.csv.gz"]
    if not all(p.exists() for p in files):return known
    players,names,values = snapshot(cutoff,*[p.stat().st_mtime_ns for p in files])
    result = {}
    changed=False
    for target in targets:
        key=str(target["player_id"])
        if key in frozen["values"]:
            if frozen["values"][key] is not None:result[target["player_id"]]=deepcopy(frozen["values"][key])
            continue
        changed=True
        frozen["values"][key]=None
        row=match_market_profile(target["profile"],[target["name"],*target.get("aliases",[])],names)
        value=values.get(row["player_id"]) if row else None
        if not value:
            continue
        age_days=(date.fromisoformat(cutoff)-date.fromisoformat(value["date"])).days
        # A stale or absent value has no effect; it is never interpreted as zero ability.
        eligible=0<=age_days<=365
        result[target["player_id"]]={**value,"source":"transfermarkt-datasets",
            "source_url":SOURCE_URL,"source_player_id":int(row["player_id"]),"age_days":age_days,
            "eligible":eligible,"match":"unique_exact_name_and_birth_date","status":SOURCE_STATUS,
            "position":row.get("position"),"sub_position":row.get("sub_position")}
        frozen["values"][key]=deepcopy(result[target["player_id"]])
    if frozen_path and changed:
        temporary=frozen_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(frozen,ensure_ascii=False))
        temporary.replace(frozen_path)
    return result


def lookup_values(targets,cutoff):
    if not ROOT.exists():return {}
    # Serialise read/append across both web workers and CLI processes.
    import fcntl
    with (ROOT/".snapshot.lock").open("a") as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
        return _lookup_values(targets,cutoff)

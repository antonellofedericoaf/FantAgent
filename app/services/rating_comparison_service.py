"""Separate provider ratings with conservative per-fixture identity evidence."""
from collections import Counter, defaultdict
from html import unescape
from functools import lru_cache
import re
import unicodedata
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.normalization.season import parse_diretta_date
from app.normalization.team_names import canonical_team_name
from app.normalization.player_names import TRANSLITERATION


@lru_cache(maxsize=8192)
def tokens(value):
    plain=unescape(value or "").translate(TRANSLITERATION).replace("'", "").replace("\u2019", "")
    plain="".join(c for c in unicodedata.normalize("NFKD",plain).casefold() if not unicodedata.combining(c))
    return tuple(re.findall(r"[a-z0-9]+",plain))


@lru_cache(maxsize=32768)
def compatible_names(first,second):
    a,b=tokens(first),tokens(second)
    if not a or not b:return False
    if Counter(a)==Counter(b):return True
    if all(len(t)>1 for t in a+b) and min(len(a),len(b))>=2 and (Counter(a)<=Counter(b) or Counter(b)<=Counter(a)):
        return True
    for short,full,original in ((a,b,first),(b,a,second)):
        prefixes = {tokens(value)[0] for value in re.findall(r"(?<!\w)([^\W\d_])\.",unescape(original or ""),re.UNICODE) if tokens(value)}
        initials=[t for t in short if len(t)==1 or t in prefixes]
        family=[t for t in short if len(t)>1 and t not in prefixes]
        if len(initials)!=1 or not family or any(len(t)<4 for t in family):continue
        if any(len(t)<2 for t in full) or not Counter(family)<=Counter(full):continue
        given=list((Counter(full)-Counter(family)).elements())
        if given and any(t.startswith(initials[0]) for t in given):return True
    return False


class RatingComparisonService:
    def __init__(self,engine=None):self.engine=engine or default_engine

    @staticmethod
    def key(pid,day,home,away):
        parsed=parse_diretta_date(str(day))
        return pid,str(parsed or str(day)[:10]),canonical_team_name(home),canonical_team_name(away)

    @classmethod
    def associate(cls,rows,aliases=None,profiles=None):
        """Read-time links only. Missing or ambiguous evidence never invents a vote."""
        aliases=aliases or {};profiles=profiles or {}
        def canonical(pid):
            seen=set()
            while pid in aliases and pid not in seen:seen.add(pid);pid=aliases[pid]
            return pid
        groups=defaultdict(list);result={}
        for raw in rows:
            row={**raw,"canonical_id":canonical(raw["player_id"])}
            key=cls.key(row["canonical_id"],row["date"],row["home_team"],row["away_team"])
            groups[key[1:]].append(row)
            if row["source"]=="diretta" and row.get("rating") is not None:
                result.setdefault(key,row["rating"])
        for fixture in groups.values():
            if not parse_diretta_date(str(fixture[0].get('date') or '')):continue
            direct=[r for r in fixture if r["source"]=="diretta"]
            api=[r for r in fixture if r["source"]=="api_football"]
            reserved={r["canonical_id"] for r in direct}&{r["canonical_id"] for r in api}
            candidates=defaultdict(set);reverse=defaultdict(set)
            for target in api:
                pid=target["canonical_id"];profile=profiles.get(pid,{})
                names=[target.get("name"),profile.get("name"),
                       " ".join(v for v in (profile.get("firstname"),profile.get("lastname")) if v)]
                side=canonical_team_name(target.get("team") or "")
                if side not in {canonical_team_name(target["home_team"]),canonical_team_name(target["away_team"])}:continue
                for source in direct:
                    if source["canonical_id"]==pid or source["canonical_id"] in reserved:continue
                    if side!=canonical_team_name(source.get("team") or ""):continue
                    if not any(compatible_names(name,source.get("name")) for name in names):continue
                    candidates[pid].add(source["canonical_id"]);reverse[source["canonical_id"]].add(pid)
            for target in api:
                pid=target["canonical_id"];options=candidates[pid]
                if len(options)!=1:continue
                source_id=next(iter(options))
                if len(reverse[source_id])!=1:continue
                sources=[r for r in direct if r["canonical_id"]==source_id]
                if len({(r.get("minutes"),r.get("starter"),r.get("rating")) for r in sources})!=1:continue
                source=sources[0]
                if source.get("rating") is None:continue
                if source.get("minutes") is None or target.get("minutes") is None:continue
                if abs(source["minutes"]-target["minutes"])>1:continue
                if source.get("starter") is None or target.get("starter") is None:continue
                if bool(source["starter"])!=bool(target["starter"]):continue
                key=cls.key(pid,target["date"],target["home_team"],target["away_team"])
                result.setdefault(key,source["rating"])
        return result

    def load(self,season):
        if getattr(getattr(self.engine,"dialect",None),"name","postgresql")!="postgresql":return {}
        with self.engine.connect() as c:
            aliases=dict(c.execute(text("SELECT source_player_id,target_player_id FROM player_merges")).all())
            rows=[dict(r) for r in c.execute(text("""SELECT a.player_id,a.source,a.minutes,a.starter,a.rating,
                p.name,COALESCE(v.context->>'team',t.name) AS team,m.date,m.home_team,m.away_team
                FROM appearances a JOIN matches m ON m.id=a.match_id JOIN players p ON p.id=a.player_id
                LEFT JOIN teams t ON t.id=p.team_id LEFT JOIN vt90_ratings v ON v.appearance_id=a.id
                WHERE a.source IN ('diretta','api_football') AND (a.played IS TRUE OR a.minutes>0)
                AND m.football_season=:season ORDER BY a.id DESC"""),{"season":season}).mappings()]
            profiles={r[0]:r[1] for r in c.execute(text("""SELECT local_player_id,payload FROM api_football_datasets
                WHERE kind='player_profile' AND local_player_id IS NOT NULL ORDER BY imported_at,id"""))}
        return self.associate(rows,aliases,profiles)

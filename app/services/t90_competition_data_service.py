"""Private, read-only views of real foreign competition data and provisional pure VT90."""
from collections import defaultdict
import re
import unicodedata
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.analysis.voto_tattica90 import MODEL_VERSION
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.t90_competition_import_service import COMPETITIONS
from app.services.t90_competition_rating_service import fixture_hash

ROLES = {"Goalkeeper": "P", "Defender": "D", "Midfielder": "C", "Attacker": "A", "G": "P", "D": "D", "M": "C", "F": "A"}


def full_name(profile):
    """First given name + published family name; preserve compound surnames."""
    first = str(profile.get("firstname") or "").strip().split()
    if not first:
        return profile.get("name") or "—"
    common = str(profile.get("name") or "").strip()
    parts = common.split()
    if len(parts)==1 and not common.endswith("."):
        return common  # Keep established single-name identities such as Bremer or Dodô.
    # The published name already chooses the family name (E. Haaland, David Raya).
    if len(parts)>1 and (parts[0].rstrip(".").casefold() == first[0].casefold()
            or parts[0].endswith(".") and parts[0][0].casefold()==first[0][0].casefold()):
        family = " ".join(parts[1:])
    else:
        family = str(profile.get("lastname") or "").strip()
    return (first[0]+" "+family).strip() if family else common or first[0]


def search_key(value):
    value = str(value).casefold().translate(str.maketrans({"ø": "o", "ł": "l", "đ": "d", "æ": "ae", "ß": "ss"}))
    return "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))


class T90CompetitionDataService:
    def __init__(self, competition, season, engine=None):
        ApiFootballTeamResolver.season_year(season)
        if competition != "premier-league":
            raise HTTPException(404, "Campionato reale non ancora attivo.")
        self.competition, self.season = competition, season
        self.league = COMPETITIONS[competition]["id"]
        self.engine = engine or default_engine
        self.scope = {"league": self.league, "season": season}

    def data(self):
        with self.engine.connect() as c:
            rows = [dict(r) for r in c.execute(text("""SELECT kind,external_id,external_team_id,
                external_player_id,external_fixture_id,payload FROM t90_competition_datasets
                WHERE league_id=:league AND season=:season AND kind IN
                (\'league\',\'team\',\'fixture\',\'fixture_detail\',\'squad_player\',\'player_profile\',\'player_season\',\'standing\')"""), self.scope).mappings()]
        if not rows:
            raise HTTPException(404, "Nessun dato importato per questa stagione.")
        grouped = defaultdict(list)
        for row in rows:
            grouped[row["kind"]].append(row)
        return grouped

    def ratings(self, data, detail=False, inputs=False):
        hashes = {r["external_fixture_id"]: fixture_hash(r["payload"]) for r in data["fixture_detail"]}
        with self.engine.connect() as c:
            rows = [dict(r) for r in c.execute(text("""SELECT fixture_id,player_id,team_id,vt90,minutes,
                appearance,sv_reason,coverage,calculated_at,source_hash,model_version,fantasy_vote"""+
                (",input_data" if detail or inputs else "")+(",breakdown,fantasy_breakdown" if detail else "")+""" FROM t90_competition_ratings
                WHERE league_id=:league AND season=:season AND model_version=:model"""),
                {**self.scope, "model": MODEL_VERSION}).mappings()]
        return [r for r in rows if hashes.get(r["fixture_id"]) == r["source_hash"]]

    def summary(self):
        data = self.data()
        with self.engine.connect() as c:
            updated = c.execute(text("""SELECT max(fetched_at) FROM t90_competition_responses
                WHERE league_id=:league AND season=:season"""), self.scope).scalar()
        votes = self.ratings(data)
        return {"competition": self.competition, "name": COMPETITIONS[self.competition]["name"],
                "season": self.season, "mode": "real_data", "updated_at": updated,
                "teams": len(data["team"]), "players": len({r["external_player_id"] for r in data["squad_player"]}),
                "fixtures": len(data["fixture"]), "finished": len(data["fixture_detail"]),
                "rated": sum(r["vt90"] is not None for r in votes), "rating_status": "provisional",
                "official": False, "game_ready": True, "official_scoring_ready": False, "game_mode": "classic",
                "teams_list": [{"id": r["external_team_id"], "name": r["payload"]["team"]["name"]} for r in data["team"]],
                "rounds": sorted({int(m[1]) for r in data["fixture"]
                    if (m := re.search(r"(\d+)$", str(r["payload"]["league"].get("round") or "")))})}

    def players(self, team=None, role=None, query="", offset=0, limit=50):
        data = self.data()
        profiles = {r["external_player_id"]: r["payload"] for r in data["player_profile"]}
        stats = defaultdict(list)
        votes = defaultdict(list)
        for row in data["player_season"]:
            stats[row["external_player_id"]].append(row["payload"]["statistics"])
        for row in self.ratings(data):
            if row["vt90"] is not None:
                votes[row["player_id"]].append(float(row["vt90"]))
        names = {r["external_team_id"]: r["payload"]["team"]["name"] for r in data["team"]}
        result = []
        for row in data["squad_player"]:
            p = row["payload"]; pid = row["external_player_id"]; tid = row["external_team_id"]
            profile = profiles.get(pid, p)
            position = ROLES.get(p.get("position"))
            name = full_name(profile)
            if team is not None and tid != team or role and position != role or query and search_key(query) not in search_key(name+" "+p.get("name", "")):
                continue
            spells = stats[pid]
            def total(group, key):
                values = [(s.get(group) or {}).get(key) for s in spells]
                return sum(values) if values and all(isinstance(v, (int, float)) for v in values) else None
            result.append({"id": pid, "name": name, "short_name": p.get("name"), "team_id": tid, "team": names.get(tid),
                           "role": position, "minutes": total("games", "minutes"), "appearances": total("games", "appearences"),
                           "goals": total("goals", "total"), "assists": total("goals", "assists"),
                           "vt90": round(sum(votes[pid])/len(votes[pid]), 2) if votes[pid] else None,
                           "vt90_samples": len(votes[pid]), "quotation": None})
        result.sort(key=lambda r: (-(r["minutes"] or 0), r["name"], r["id"]))
        return {"items": result[offset:offset+limit], "total": len(result), "offset": offset, "limit": limit,
                "rating_status": "provisional", "quotations_available": False}

    def fixtures(self, number=None, team=None):
        data = self.data()
        result = []
        for row in data["fixture"]:
            p = row["payload"]; fid = p["fixture"]["id"]
            match = re.search(r"(\d+)$", str(p["league"].get("round") or ""))
            day = int(match[1]) if match else None
            if number is not None and day != number:
                continue
            if team is not None and team not in {p["teams"][s]["id"] for s in ("home", "away")}:
                continue
            result.append({"id": fid, "round": day, "kickoff": p["fixture"]["date"],
                           "status": p["fixture"]["status"]["short"], "home": p["teams"]["home"],
                           "away": p["teams"]["away"], "score": p.get("goals"),
                           "has_details": any(d["external_fixture_id"] == fid for d in data["fixture_detail"])})
        result.sort(key=lambda r: (r["kickoff"], r["id"]))
        return {"items": result}

    def standings(self):
        data = self.data()
        return {"items": sorted((r["payload"] for r in data["standing"]), key=lambda r: r["rank"])}

    def fixture(self, fixture_id):
        data = self.data()
        row = next((r["payload"] for r in data["fixture"] if r["external_fixture_id"] == fixture_id), None)
        if row is None:
            raise HTTPException(404, "Partita non trovata in questo campionato e stagione.")
        payload = next((r["payload"] for r in data["fixture_detail"] if r["external_fixture_id"] == fixture_id), None)
        if payload is None:
            return {"fixture": row, "players": [], "official": False, "rating_status": "not_played"}
        votes = {(r["player_id"], r["team_id"]): r for r in self.ratings(data) if r["fixture_id"] == fixture_id}
        profiles = {r["external_player_id"]: r["payload"] for r in data["player_profile"]}
        starters = {i["player"]["id"] for line in payload.get("lineups") or [] for i in line.get("startXI") or []}
        items = []
        for group in payload.get("players") or []:
            for player in group.get("players") or []:
                pid = player["player"]["id"]; tid = group["team"]["id"]
                vote = votes.get((pid, tid))
                raw = (player.get("statistics") or [{}])[0]
                items.append({"id": pid, "name": full_name(profiles.get(pid, player["player"])), "team_id": tid,
                              "role": ROLES.get((raw.get("games") or {}).get("position")), "starter": pid in starters,
                              "minutes": vote["minutes"] if vote else (raw.get("games") or {}).get("minutes"),
                              "vt90": vote["vt90"] if vote else None, "appearance": vote["appearance"] if vote else "not_available",
                              "sv_reason": vote["sv_reason"] if vote else None, "coverage": vote["coverage"] if vote else None})
        return {"fixture": row, "players": items, "official": False, "rating_status": "provisional"}

    def vote(self, fixture_id, player_id):
        data = self.data()
        row = next((r for r in self.ratings(data, True) if r["fixture_id"] == fixture_id and r["player_id"] == player_id), None)
        if row is None:
            raise HTTPException(404, "Voto non disponibile o da ricalcolare.")
        row = {k: v for k, v in row.items() if k not in {"source_hash", "input_data"}}
        return {**row, "official": False, "rating_status": "provisional"}

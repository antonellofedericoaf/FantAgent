"""Read availability from validated API archives without scraping or guessing names."""
from datetime import date, datetime, timedelta, timezone
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.normalization.season import football_season_from_date
from app.normalization.team_names import canonical_team_name


def as_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def api_status(player):
    reason = str(player.get("reason") or "").casefold()
    if str(player.get("type") or "").casefold() == "questionable":
        return "doubtful"
    if any(word in reason for word in ("suspension", "suspended", "red card", "yellow card")):
        return "suspended"
    if any(word in reason for word in ("national team", "international duty")):
        return "international_duty"
    if any(word in reason for word in ("personal", "family", "bereavement")):
        return "personal"
    if any(word in reason for word in (
        "injur", "illness", "surgery", "fitness", "knee", "ankle", "muscle",
        "thigh", "calf", "hamstring", "achilles", "groin", "back", "shoulder",
        "fractur", "concussion", "virus", "flu", "fever", "tendon", "ligament",
        "strain", "sprain", "overload", "knock", "toe", "hip", "foot", "heel",
    )):
        return "injured"
    # Missing a fixture does not by itself prove an injury.
    return "not_called"


class ApiFootballAvailabilityService:
    MAX_AGE_DAYS = 7
    FIXTURE_WINDOW_DAYS = 10

    def __init__(self, engine=None):
        self.engine = engine or default_engine

    def load(self, team_name, on_date=None):
        reference = as_date(on_date) if on_date else date.today()
        if reference is None:
            raise ValueError("on_date deve usare il formato YYYY-MM-DD.")
        season = football_season_from_date(reference)
        with self.engine.connect() as c:
            players = [dict(r) for r in c.execute(text("""SELECT p.id,p.name,p.status,
                p.external_source,p.external_id,t.name AS team FROM players p
                JOIN teams t ON t.id=p.team_id WHERE p.status IS DISTINCT FROM 'MERGED'""")).mappings()
                if canonical_team_name(r["team"]) == canonical_team_name(team_name)]
            merges = dict(c.execute(text("SELECT source_player_id,target_player_id FROM player_merges")).all())

            def canonical(pid):
                seen = set()
                while pid in merges and pid not in seen:
                    seen.add(pid)
                    pid = merges[pid]
                return pid

            by_external = {}
            for pid, external in c.execute(text("""SELECT player_id,external_id
                FROM player_external_identities WHERE source='api_football'""")):
                by_external.setdefault(str(external), set()).add(canonical(pid))
            for p in players:
                if p["external_source"] == "api_football":
                    by_external.setdefault(str(p["external_id"]), set()).add(canonical(p["id"]))
            external_by_person = {}
            for external, ids in by_external.items():
                if len(ids) == 1:
                    external_by_person.setdefault(next(iter(ids)), set()).add(external)
            for p in players:
                p["api_ids"] = external_by_person.get(canonical(p["id"]), set())
            snapshot = c.execute(text("""SELECT response,status,fetched_at
                FROM api_football_responses WHERE endpoint='injuries'
                AND parameters->>'league'='135' AND parameters->>'season'=:year
                ORDER BY fetched_at DESC LIMIT 1"""), {"year":season.split("-")[0]}).mappings().first()
            fixtures = [r[0] for r in c.execute(text("""SELECT payload
                FROM api_football_datasets WHERE season=:season AND league_id=135 AND kind='fixture'"""),
                {"season":season})]
            history = [dict(r) for r in c.execute(text("""SELECT external_player_id,payload,imported_at
                FROM api_football_datasets WHERE season=:season AND kind='sidelined'"""),
                {"season":season}).mappings()]
        return self.evaluate(players, fixtures, dict(snapshot) if snapshot else None, history, reference)

    @classmethod
    def evaluate(cls, players, fixtures, snapshot, history, reference):
        """Fixture absences expire with that fixture; an empty valid response is meaningful."""
        result = {"statuses":{}, "history":[], "checked_at":None, "source":"api_football"}
        team_names = {canonical_team_name(p["team"]) for p in players}
        candidates = []
        for game in fixtures:
            fixture = game.get("fixture") or {}
            day = as_date(fixture.get("date"))
            sides = game.get("teams") or {}
            if not day or not reference <= day <= reference + timedelta(days=cls.FIXTURE_WINDOW_DAYS):
                continue
            if (fixture.get("status") or {}).get("short") in {"PST", "CANC", "ABD", "TBD"}:
                continue
            if any(canonical_team_name((sides.get(side) or {}).get("name")) in team_names for side in ("home", "away")):
                candidates.append((day, str(fixture.get("id")), game))
        target = min(candidates, key=lambda x:(x[0],x[1])) if candidates else None
        checked = snapshot.get("fetched_at") if snapshot else None
        usable = bool(snapshot and snapshot.get("status") in {"complete", "empty"}
                      and isinstance(snapshot.get("response"), list) and checked)
        if usable and reference == date.today():
            now = datetime.now(timezone.utc)
            checked_utc = checked.replace(tzinfo=timezone.utc) if checked.tzinfo is None else checked
            usable = timedelta(0) <= now - checked_utc <= timedelta(days=cls.MAX_AGE_DAYS)
        absences = {}
        if usable and target:
            for row in snapshot["response"]:
                fixture = row.get("fixture") or {}
                team = canonical_team_name((row.get("team") or {}).get("name"))
                if str(fixture.get("id")) != target[1] or team not in team_names:
                    continue
                player = row.get("player") or {}
                absences.setdefault(str(player.get("id")), []).append(player)
            result["checked_at"] = checked
            for p in players:
                if p["status"] != "ACTIVE" or not p["api_ids"]:
                    continue
                matches = [r for external in p["api_ids"] for r in absences.get(external, [])]
                # Conflicting provider records are left unverified.
                states = {api_status(r) for r in matches}
                if len(states) > 1:
                    continue
                status = next(iter(states)) if states else "active"
                result["statuses"][p["name"]] = {
                    "status":status, "reason":matches[0].get("reason") if matches else None,
                    "source":"api_football", "checked_at":checked,
                    "reference_date":reference.isoformat(), "fixture_id":target[1],
                    "fixture_date":target[0].isoformat(),
                }
        seen = set()
        for row in history:
            raw = row["payload"]
            start, end = as_date(raw.get("start")), as_date(raw.get("end"))
            if not start or (raw.get("end") and not end) or (end and end < start):
                continue
            for p in players:
                if str(row["external_player_id"]) not in p["api_ids"]:
                    continue
                key = (p["id"], start, end, raw.get("type"))
                if key in seen:
                    continue
                seen.add(key)
                current = result["statuses"].get(p["name"], {})
                active = start <= reference and (end >= reference if end else current.get("status") == "injured")
                if reference == date.today() and current:
                    active = active and current.get("status") == "injured"
                result["history"].append({
                    "team":p["team"], "player":p["name"], "start_date":start.isoformat(),
                    "end_date":end.isoformat() if end else None, "injury_type":raw.get("type"),
                    "days":max(0, ((end or reference)-start).days+1), "active":active,
                    "source":"api_football",
                })
        # Current notices without a matching dated history use the observation
        # date explicitly, never an invented injury onset or an unlimited absence.
        for p in players:
            current = result["statuses"].get(p["name"], {})
            if current.get("status") != "injured" or any(
                r["player"] == p["name"] and r["active"] for r in result["history"]
            ):
                continue
            observed = min(reference, checked.date())
            result["history"].append({
                "team":p["team"], "player":p["name"], "start_date":observed.isoformat(),
                "end_date":target[0].isoformat(), "injury_type":
                    (current.get("reason") or "Infortunio") + " (data della segnalazione; inizio non fornito)",
                "days":None, "active":True, "source":"api_football",
            })
        result["history"].sort(key=lambda r:(r["start_date"],r["player"]), reverse=True)
        return result

    def current_statuses(self, team_name, on_date=None):
        return self.load(team_name, on_date)["statuses"]

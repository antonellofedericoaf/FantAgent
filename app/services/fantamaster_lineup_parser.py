"""Parse FantaMaster's public live feed, using only its own 'fm' selections."""
import math
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from app.services.probable_editorial_parsers import MONTHS

ROME = ZoneInfo("Europe/Rome")


def probability(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) and 0 <= value <= 100 else None


def updated_at(data):
    try:
        return datetime.strptime(data["last_updated"], "%d/%m/%Y %H:%M").replace(tzinfo=ROME)
    except (KeyError, TypeError, ValueError):
        return None


def kickoff_at(value, updated):
    if not isinstance(value, str) or updated is None:
        return None
    match = re.search(r"(\d{1,2})\s+([a-z]+),?\s+(\d{1,2}):(\d{2})", value.casefold())
    if not match or match[2] not in MONTHS:
        return None
    choices = []
    for year in (updated.year - 1, updated.year, updated.year + 1):
        try:
            choices.append(datetime(year, MONTHS[match[2]], int(match[1]), int(match[3]), int(match[4]), tzinfo=ROME))
        except ValueError:
            continue
    return min(choices, key=lambda d: abs(d - updated)) if choices else None


def parse_fantamaster_live(data):
    if not isinstance(data, dict):
        raise ValueError("Risposta FantaMaster non valida.")
    updated = updated_at(data)
    if updated is None:
        raise ValueError("Data di aggiornamento FantaMaster non disponibile.")
    fixtures = data.get("lineups")
    if not isinstance(fixtures, list):
        raise ValueError("Elenco partite FantaMaster non valido.")
    profiles = data.get("players") or {}
    result = []
    for fixture in fixtures[:20]:
        own = fixture.get("fm")
        kickoff = kickoff_at(fixture.get("date"), updated)
        if not isinstance(own, dict) or not kickoff or not fixture.get("home") or not fixture.get("away"):
            continue
        teams = []
        for side in ("home", "away"):
            starters, signals, ballots = [], [], []
            for field, target, status in (("lineup", starters, "starter"), ("bench", signals, "bench")):
                entries = own.get(side + "_" + field) or []
                if not isinstance(entries, list):
                    continue
                for entry in entries[:60]:
                    name = entry.get("player")
                    if not isinstance(name, str) or not name.strip():
                        continue
                    row = {"player": name.strip(), "status": status}
                    chance = probability(entry.get("prob"))
                    if chance is not None:
                        row["published_probability"] = chance
                    profile = profiles.get(name) or {}
                    row["position"] = {"P": "goalkeeper", "D": "defender", "C": "midfielder", "A": "forward"}.get(profile.get("role"))
                    target.append(row)
            for entry in own.get(side + "_uncertain") or []:
                first, second = entry.get("player1"), entry.get("player2")
                if not first or not second or first == second:
                    continue
                ballot = {"first": first, "second": second, "basis": "published_ballot"}
                for key, raw in (("first_probability", "prob1"), ("second_probability", "prob2")):
                    value = probability(entry.get(raw))
                    if value is not None:
                        ballot[key] = value
                ballots.append(ballot)
            teams.append({"team": fixture[side], "formation": own.get(side + "_mod"),
                          "starters": starters, "signals": signals, "ballots": ballots})
        result.append({"home_team": fixture["home"], "away_team": fixture["away"],
                       "kickoff_at": kickoff.isoformat(), "published_at": updated.isoformat(),
                       "teams": teams})
    return result

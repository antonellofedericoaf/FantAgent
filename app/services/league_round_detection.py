"""Suggest a Serie A round from explicit participation and standard bonus patterns.

Editorial base votes are not comparable with VT90. Missing records are unknown,
never evidence of an absence. League round numbers and file dates are not dates
of the underlying Serie A matches.
"""
import math
from collections import defaultdict

from sqlalchemy import text

from app.database.connection import engine
from app.services.league_automatic_service import match_player
from app.services.league_player_matcher import round_catalogue
from app.services.league_round_service import FINISHED, round_defaults
from app.services.vt90_view_service import Vt90ViewService


def number(value):
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def source_state(player):
    state = player.get("appearance")
    if state in {"played", "sv", "unknown"}:
        return state
    return "played" if number(player.get("vote")) is not None else "unknown"


def round_evidence(players, rows):
    agreed = weight = 0.0
    compared = informative = bonus_matches = 0
    for pid, player in players.items():
        row = rows.get(pid)
        state = source_state(player)
        if not row or state == "unknown":
            continue
        minutes = number(row.get("minutes"))
        played = row.get("played")
        explicit_absence = played is False or minutes == 0
        explicit_presence = played is True and minutes is not None and minutes > 0
        row_weight = row_agreed = 0.0
        if state == "played" and (explicit_presence or explicit_absence):
            row_weight += 1
            row_agreed += 1 if explicit_presence else 0
        elif state == "sv" and (explicit_absence or (explicit_presence and minutes >= 45)):
            # Short appearances can legitimately receive no editorial vote.
            row_weight += 1
            row_agreed += 1 if explicit_absence else 0
        vote, fantasy = number(player.get("vote")), number(player.get("fantasy_vote"))
        vt90, fvt90 = number(row.get("vt90")), number(row.get("fvt90"))
        if (state == "played" and explicit_presence and vote is not None and fantasy is not None
                and vt90 is not None and fvt90 is not None and not row.get("fantasy_missing")):
            observed, archived = fantasy-vote, fvt90-vt90
            # Only compare the difference, never editorial vs statistical base votes.
            nonzero = abs(observed) > .11 or abs(archived) > .11
            delta_weight = 2 if nonzero else .5
            equal = abs(observed-archived) <= .11
            row_weight += delta_weight
            row_agreed += delta_weight if equal else 0
            informative += int(nonzero)
            bonus_matches += int(nonzero and equal)
        if row_weight:
            compared += 1
            weight += row_weight
            agreed += row_agreed
    known = sum(source_state(p) != "unknown" for p in players.values())
    return {"score": round(agreed/weight, 4) if weight else 0,
            "compared_players": compared, "matched_players": known,
            "coverage": round(compared/known, 4) if known else 0,
            "distinctive_bonuses": informative, "matching_bonuses": bonus_matches}


def detect_round(fixture, candidates, records, selected_round, latest_round, *,
                 learned=None, finished_match_ids=None):
    canonical = {source: c["player_id"] for c in candidates
                 for source in [c["player_id"], *c.get("source_ids", [])]}
    players, conflicting = {}, set()
    for side in ("home", "away"):
        for player in fixture[side]["players"]:
            pid, _, _ = match_player(player, candidates, learned or {})
            if pid is None:
                continue
            if pid in players and any(players[pid].get(k) != player.get(k)
                                      for k in ("appearance", "vote", "fantasy_vote")):
                conflicting.add(pid)
            players[pid] = player
    for pid in conflicting:
        players.pop(pid, None)
    grouped, duplicates = defaultdict(dict), set()
    for row in records:
        day = row.get("round")
        if (not isinstance(day, int) or not 1 <= day <= 38 or row.get("is_stale")
                or (finished_match_ids is not None and row["match_id"] not in finished_match_ids)):
            continue
        pid = canonical.get(row["player_id"], row["player_id"])
        if pid not in players:
            continue
        previous = grouped[day].get(pid)
        if previous is not None and previous["match_id"] != row["match_id"]:
            duplicates.add((day, pid))
        elif previous is None or (row.get("coverage") or 0) > (previous.get("coverage") or 0):
            grouped[day][pid] = row
    for day, pid in duplicates:
        grouped[day].pop(pid, None)
    ranked = sorted(({"round": day, **round_evidence(players, rows)}
                     for day, rows in grouped.items()),
                    key=lambda r: (-r["score"], -r["compared_players"], r["round"]))
    eligible = [r for r in ranked if r["compared_players"] >= 12 and r["coverage"] >= .7]
    best = eligible[0] if eligible else None
    margin = (best["score"]-eligible[1]["score"]) if len(eligible) > 1 else None
    # A single populated round cannot identify an otherwise undated screenshot.
    strong = bool(best and margin is not None and best["score"] >= .9 and margin >= .12
                  and best["distinctive_bonuses"] >= 4 and best["matching_bonuses"] >= 3)
    broad = bool(best and margin is not None and best["compared_players"] >= 24
                 and best["score"] >= .85 and margin >= .2 and best["matching_bonuses"] >= 6)
    # Do not mistake missing current data for evidence of an older screenshot.
    selected_available = any(r["round"] == selected_round for r in eligible)
    reliable = (strong or broad) and selected_available
    suggested = best["round"] if reliable else None
    status = ("matched" if suggested == selected_round else "different") if reliable else (
        "uncertain" if ranked else "unavailable")
    if status == "different":
        notice = (f"Il file sembra riferirsi alla giornata Serie A {suggested}, "
                  f"diversa dalla giornata {selected_round} selezionata. "
                  "Controlla la giornata prima del confronto.")
    elif status == "matched":
        notice = (f"Presenze e bonus/malus del file sono compatibili con la giornata Serie A {suggested}. "
                  "Puoi cambiare giornata se necessario.")
    else:
        notice = ("Non riesco a riconoscere con sufficiente sicurezza la giornata del file. "
                  f"Verifica la giornata Serie A {selected_round} selezionata: "
                  "la numerazione della lega e la data del file possono essere diverse.")
    return {"status": status, "selected_round": selected_round, "latest_round": latest_round,
            "is_previous_round": (suggested < latest_round)
                if suggested is not None and latest_round is not None else None,
            "suggested_round": suggested, "notice": notice,
            "evidence": best, "alternatives": eligible[:3],
            "method": "participation_and_standard_bonus_pattern"}


class LeagueRoundDetectionService:
    @staticmethod
    def detect(fixture, season, selected_round, learned=None):
        records = Vt90ViewService().select(season, "matches")
        candidates, _ = round_catalogue(season, selected_round, season_records=records)
        with engine.connect() as c:
            finished = {r["id"] for r in c.execute(text(
                "SELECT id,status FROM matches WHERE id=ANY(:ids)"),
                {"ids": list({r["match_id"] for r in records})}).mappings()
                if str(r["status"] or "").casefold() in FINISHED}
        defaults = round_defaults(season, sorted({r["round"] for r in records if r.get("round")}))
        return detect_round(fixture, candidates, records, selected_round,
                            defaults["default_round"], learned=learned, finished_match_ids=finished)

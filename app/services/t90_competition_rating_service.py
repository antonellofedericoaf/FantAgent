"""Pure VT90 previews from foreign archives, using the existing unchanged scoring function."""
from collections import defaultdict
from dataclasses import asdict
import hashlib
import json
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.analysis.voto_tattica90 import MODEL_VERSION, calcola_vt90, conteggio
from app.services.vt90_service import match_input, fantasy_adjustment
from app.services.vt90_context_service import fixture_context, event_key
from app.services.t90_competition_import_service import COMPETITIONS, FINISHED, LOCK_KEY


def fixture_hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def fixture_ratings(payload):
    """No provider rating is substituted for VT90; unavailable metrics remain None."""
    context = fixture_context(payload)
    events = {event_key(e): e for e in payload.get("events") or []}
    counts = defaultdict(lambda: defaultdict(int))
    for event in events.values():
        if "shootout" in str(event.get("comments") or "").casefold():
            continue
        pid = (event.get("player") or {}).get("id")
        detail, kind = str(event.get("detail") or "").casefold(), str(event.get("type") or "").casefold()
        if kind == "goal":
            field = "own_goals" if detail == "own goal" else "penalties_missed" if detail == "missed penalty" else "goals"
            counts[pid][field] += 1
            if detail == "penalty":
                counts[pid]["penalty_goals"] += 1
            aid = (event.get("assist") or {}).get("id")
            if field == "goals" and aid is not None:
                counts[aid]["assists"] += 1
        if kind == "card":
            if "red" in detail or "second yellow" in detail:
                counts[pid]["red_cards"] += 1
            elif "yellow" in detail:
                counts[pid]["yellow_cards"] += 1
    starters = {p["player"]["id"] for line in payload.get("lineups") or [] for p in line.get("startXI") or []}
    bench = {p["player"]["id"] for line in payload.get("lineups") or [] for p in line.get("substitutes") or []}
    incoming = {(e.get("assist") or {}).get("id") for e in events.values()
                if str(e.get("type") or "").casefold() in {"subst", "substitution"}}
    positions = {p["player"]["id"]: p["player"].get("pos") for line in payload.get("lineups") or []
                 for p in (line.get("startXI") or [])+(line.get("substitutes") or [])}
    output = []
    for group in payload.get("players") or []:
        tid = group["team"]["id"]
        for item in group.get("players") or []:
            pid = item["player"]["id"]
            raw = (item.get("statistics") or [{}])[0]
            games, goals, cards, penalty = (raw.get(k) or {} for k in ("games", "goals", "cards", "penalty"))
            minutes = conteggio(games.get("minutes"))
            unplayed = minutes in (None, 0) and pid in bench and pid not in incoming and games.get("rating") is None
            if unplayed:
                minutes = 0
            fields = {
                "goals": goals.get("total"), "assists": goals.get("assists"),
                "penalty_goals": penalty.get("scored"), "penalties_missed": penalty.get("missed"),
                "yellow_cards": cards.get("yellow"), "red_cards": cards.get("red"), "own_goals": None,
            }
            bonus = {}
            for name, value in fields.items():
                known = conteggio(value)
                if context["clutch_complete"] and isinstance(payload.get("events"), list):
                    known = max(known or 0, counts[pid].get(name, 0))
                if known is not None:
                    bonus[name] = known
            if conteggio(penalty.get("saved")) is not None:
                bonus["penalties_saved"] = conteggio(penalty["saved"])
            row = {"raw_stats": {"api_football": raw}, "minutes": minutes, "starter": pid in starters,
                   "position": positions.get(pid), "goals": goals.get("total"), "assists": goals.get("assists")}
            data = match_input(row, bonus, context, pid, pid, None)
            result = calcola_vt90(data)
            fantasy = fantasy_adjustment(data)
            fantasy_vote = round(result.vt90+fantasy["delta"], 1) if result.vt90 is not None and fantasy["delta"] is not None else None
            reason = "non_sceso_in_campo" if unplayed else result.breakdown.get("motivo_sv")
            appearance = "played" if result.vt90 is not None else "sv" if (
                unplayed or reason == "meno_di_15_minuti_senza_eventi_decisivi") else "not_available"
            # Retain only the pure statistical score and its mathematical explanation.
            breakdown = {k: v for k, v in result.breakdown.items() if k != "calibrazione"}
            breakdown.update(motivo_sv=reason, fonte="api_football", stato="provvisorio",
                             dati_avanzati_disponibili=False, revisione_completata=False)
            output.append({"fixture": payload["fixture"]["id"], "player": pid, "team": tid,
                           "vt90": result.vt90, "minutes": minutes, "appearance": appearance,
                           "reason": reason, "coverage": breakdown.get("copertura_metriche"),
                           "fantasy": fantasy_vote, "fantasy_breakdown": json.dumps(fantasy, allow_nan=False),
                           "input": json.dumps(asdict(data), allow_nan=False),
                           "breakdown": json.dumps(breakdown, allow_nan=False)})
    return output


class T90CompetitionRatingService:
    def __init__(self, competition, season, engine=None):
        from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
        ApiFootballTeamResolver.season_year(season)
        if competition not in COMPETITIONS:
            raise ValueError("Campionato non disponibile.")
        self.competition, self.season = competition, season
        self.league = COMPETITIONS[competition]["id"]
        self.engine = engine or default_engine

    def recompute(self):
        with self.engine.connect() as lock:
            acquired = lock.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}).scalar()
            lock.commit()
            if not acquired:
                raise RuntimeError("Import o calcolo già in corso; riprova al termine.")
            try:
                return self._recompute()
            finally:
                lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
                lock.commit()

    def _recompute(self):
        scope = {"league": self.league, "season": self.season}
        with self.engine.connect() as c:
            sources = c.execute(text("""SELECT d.payload,r.status FROM t90_competition_datasets d
                JOIN t90_competition_responses r USING(league_id,season,request_key)
                WHERE d.league_id=:league AND d.season=:season AND d.kind='fixture_detail'"""), scope).mappings().all()
        output, hashes = [], {}
        for source in sources:
            payload = source["payload"]
            if source["status"] != "complete" or payload["fixture"]["status"]["short"] not in FINISHED:
                continue
            if payload["league"]["id"] != self.league or payload["league"]["season"] != int(self.season[:4]):
                raise ValueError("Partita di campionato o stagione diversi.")
            digest = fixture_hash(payload)
            rows = fixture_ratings(payload)
            hashes[payload["fixture"]["id"]] = digest
            output.extend({**r, **scope, "model": MODEL_VERSION, "hash": digest} for r in rows)
        with self.engine.begin() as c:
            c.execute(text("""DELETE FROM t90_competition_ratings WHERE league_id=:league AND season=:season
                AND NOT(fixture_id=ANY(:ids))"""), {**scope, "ids": list(hashes)})
            if output:
                c.execute(text("""INSERT INTO t90_competition_ratings
                    (league_id,season,fixture_id,player_id,team_id,model_version,source_hash,vt90,minutes,
                     appearance,sv_reason,coverage,input_data,breakdown,fantasy_vote,fantasy_breakdown)
                    VALUES(:league,:season,:fixture,:player,:team,:model,:hash,:vt90,:minutes,
                     :appearance,:reason,:coverage,CAST(:input AS jsonb),CAST(:breakdown AS jsonb),:fantasy,CAST(:fantasy_breakdown AS jsonb))
                    ON CONFLICT(league_id,season,fixture_id,player_id) DO UPDATE SET
                     team_id=EXCLUDED.team_id,model_version=EXCLUDED.model_version,source_hash=EXCLUDED.source_hash,
                     vt90=EXCLUDED.vt90,minutes=EXCLUDED.minutes,appearance=EXCLUDED.appearance,
                     sv_reason=EXCLUDED.sv_reason,coverage=EXCLUDED.coverage,input_data=EXCLUDED.input_data,
                     breakdown=EXCLUDED.breakdown,fantasy_vote=EXCLUDED.fantasy_vote,
                     fantasy_breakdown=EXCLUDED.fantasy_breakdown,calculated_at=now()
                    WHERE t90_competition_ratings.source_hash<>EXCLUDED.source_hash
                     OR t90_competition_ratings.model_version<>EXCLUDED.model_version"""), output)
        return {"competition": self.competition, "season": self.season, "model": MODEL_VERSION,
                "fixtures": len(hashes), "players": len(output),
                "rated": sum(r["vt90"] is not None for r in output), "official": False,
                "status": "provisional", "source": "api_football"}

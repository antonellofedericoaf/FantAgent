from collections import defaultdict
import math

from sqlalchemy import text

from app.database.connection import SessionLocal
from app.services.fantacalcio_service import FantacalcioService


class SerieAIncrementalFormService:
    MODEL_VERSION = "serie_a_incremental_v1.4_fantacalcio_reliability"
    QA_SIMULATION_VERSION = "qa_scenarios_v1.3_calibrated"
    # Calibrated on observed Serie A quotation transitions. The five values
    # are: expected-vote base/slope, price-resistance base/slope and the
    # divisor which makes negative performances weigh more at high QA.
    QA_ROLE_PARAMETERS = {
        "p": (3.9704, 0.0631, 1.3410, 0.1277, 70.8763),
        "d": (4.3628, 0.0884, 2.4599, 0.0691, 16.7357),
        "c": (4.3086, 0.0945, 2.5101, 0.0772, 20.4998),
        "a": (5.2720, 0.0835, 1.4844, 0.1359, 49.3316),
    }
    QA_SCENARIOS = (
        ("rating_55", "5,5", 5.5, 5.5), ("rating_60", "6", 6.0, 6.0),
        ("rating_65", "6,5", 6.5, 6.5), ("rating_70", "7", 7.0, 7.0),
        ("assist_70", "6 + assist", 6.0, 7.0),
        ("assist_75", "6,5 + assist", 6.5, 7.5),
        ("goal_95", "6,5 + gol", 6.5, 9.5),
        ("goal_100", "7 + gol", 7.0, 10.0),
        ("goal_assist_110", "7 + gol + assist", 7.0, 11.0),
    )

    def rank(self, season, role=None, direction=None):
        if role and role not in {"goalkeeper", "defender", "midfielder", "forward"}:
            raise ValueError("Ruolo non valido.")
        if direction not in {None, "rising", "falling"}:
            raise ValueError("Andamento non valido.")
        db = SessionLocal()
        try:
            rows = db.execute(text("""
                SELECT a.player_id, p.name AS player, t.name AS team,
                       p.position, a.match_id, m.kickoff_at,
                       a.starter, a.minutes, a.rating, a.goals,
                       a.assists
                FROM appearances a
                JOIN matches m ON m.id = a.match_id
                JOIN players p ON p.id = a.player_id
                JOIN teams t ON t.id = p.team_id
                WHERE m.football_season = :season
                  AND lower(m.competition) = 'serie a'
                  AND a.played IS TRUE
                  AND COALESCE(a.minutes, 0) > 0
                  AND (
                    lower(m.home_team) = lower(t.name)
                    OR lower(m.away_team) = lower(t.name)
                  )
                ORDER BY a.player_id, m.kickoff_at
            """), {"season": season}).mappings().all()
        finally:
            db.close()

        fc_rows = FantacalcioService().latest("statistics", season)["rows"]
        fc_by_player = {
            row["player_id"]: row for row in fc_rows if row.get("player_id")
        }
        quote_rows = FantacalcioService().latest("quotations", season)["rows"]
        quotes_by_player = {
            row["player_id"]: row for row in quote_rows if row.get("player_id")
        }
        grouped = defaultdict(dict)
        for raw in rows:
            row = dict(raw)
            grouped[row["player_id"]].setdefault(row["match_id"], row)

        results = []
        for player_id, matches_by_id in grouped.items():
            matches = list(matches_by_id.values())
            position = matches[-1].get("position")
            player_role = self._role(position)
            if not player_role or (role and player_role != role):
                continue
            fc = fc_by_player.get(player_id, {})
            quote = quotes_by_player.get(player_id, {})
            qa_scenarios = self._qa_scenarios(quote, fc)
            match_scores = [self._match_score(row, fc) for row in matches]
            current = match_scores[-1]
            previous = (
                sum(match_scores[:-1]) / len(match_scores[:-1])
                if len(match_scores) > 1 else 50.0
            )
            qa_initial = quote.get("classic_initial")
            qa_current = quote.get("classic_current")
            qa_change = (
                qa_current - qa_initial
                if qa_current is not None and qa_initial is not None else 0
            )
            delta = round(current - previous + max(-3, min(3, qa_change)) * 3, 1)
            if len(matches) == 1:
                delta = round(max(-15.0, min(15.0, delta)), 1)
            movement = "rising" if delta >= 5 else "falling" if delta <= -5 else "stable"
            if direction and movement != direction:
                continue
            ratings = [row["rating"] for row in matches if row.get("rating") is not None]
            minutes = sum(row.get("minutes") or 0 for row in matches)
            starts = sum(bool(row.get("starter")) for row in matches)
            fc_rating = fc.get("average_rating")
            fantasy_average = fc.get("fantasy_average")
            serie_a_score = round(
                current * 0.45
                + (sum(match_scores) / len(match_scores)) * 0.25
                + self._rating_score(fc_rating) * 0.10
                + self._fantasy_score(fantasy_average) * 0.10
                + self._qa_trend_score(qa_change) * 0.10,
                1,
            )
            results.append({
                "model_version": self.MODEL_VERSION,
                "player_id": player_id,
                "player": matches[-1]["player"],
                "team": matches[-1]["team"],
                "position": position,
                "role": player_role,
                "matches": len(matches),
                "starts": starts,
                "starter_percentage": round(starts / len(matches) * 100, 1),
                "minutes": minutes,
                "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
                "goals": sum(row.get("goals") or 0 for row in matches),
                "assists": sum(row.get("assists") or 0 for row in matches),
                "last_match_score": round(current, 1),
                "previous_score": round(previous, 1),
                "trend_delta": delta,
                "trend": movement,
                "serie_a_score": serie_a_score,
                "fantacalcio_appearances": fc.get("appearances"),
                "fantacalcio_rating": fc_rating,
                "fantasy_average": fantasy_average,
                "qa_initial": qa_initial,
                "qa_current": qa_current,
                "qa_change": qa_change,
                "qa_simulation_model": self.QA_SIMULATION_VERSION,
                "qa_scenarios": qa_scenarios,
            })
        return sorted(
            results,
            key=lambda row: (
                row["trend_delta"] if direction else row["serie_a_score"],
                row["serie_a_score"],
            ),
            reverse=direction != "falling",
        )
    @staticmethod
    def _role(position):
        value = (position or "").casefold()
        if "goalkeeper" in value:
            return "goalkeeper"
        if "defender" in value:
            return "defender"
        if "midfielder" in value:
            return "midfielder"
        if "forward" in value:
            return "forward"
        return None

    @staticmethod
    def _clamp(value):
        return max(0.0, min(100.0, value))

    @classmethod
    def _rating_score(cls, value):
        return cls._clamp(((float(value or 5.0) - 5.0) / 5.0) * 100)

    @classmethod
    def _fantasy_score(cls, value):
        return cls._clamp(((float(value or 5.0) - 5.0) / 15.0) * 100)

    @classmethod
    def _qa_trend_score(cls, value):
        return cls._clamp(50 + float(value or 0) * 20)

    @classmethod
    def _match_score(cls, row, fc=None):
        """Score an appearance from Fantacalcio data and recent reliability."""
        fc = fc or {}
        appearances = int(fc.get("appearances") or 0)
        average_rating = cls._rating_score(fc.get("average_rating"))
        fantasy_average = cls._fantasy_score(fc.get("fantasy_average"))
        confidence = 0.70 + 0.30 * min(appearances, 5) / 5.0
        season_score = average_rating * 0.40 + fantasy_average * 0.35
        season_score = 50.0 + (season_score - 50.0) * confidence
        has_match_vote = row.get("rating") is not None
        latest_score = 50.0
        if has_match_vote:
            latest_vote = float(row["rating"]) + (row.get("goals") or 0) * 3.0 + (row.get("assists") or 0)
            latest_score = cls._fantasy_score(latest_vote)
        no_vote_penalty = 3.0 * (1.0 - min(appearances, 5) / 5.0) if not has_match_vote else 0.0
        starter = 100 if row.get("starter") else 0
        return season_score * 0.75 + latest_score * 0.20 + starter * 0.05 - no_vote_penalty

    @classmethod
    def _qa_scenarios(cls, quote, fc):
        current = quote.get("classic_current")
        initial = quote.get("classic_initial")
        role = (quote.get("classic_role") or "").casefold()
        if current is None:
            return {}
        return {
            key: cls._simulate_qa(
                current=float(current),
                initial=float(initial if initial is not None else current),
                role=role,
                appearances=int(fc.get("appearances") or 0),
                fantasy_average=fc.get("fantasy_average"),
                base_rating=base_rating,
                fantasy_vote=fantasy_vote,
                label=label,
            )
            for key, label, base_rating, fantasy_vote in cls.QA_SCENARIOS
        }

    @classmethod
    def _simulate_qa(cls, current, initial, role, appearances,
                     fantasy_average, base_rating, fantasy_vote, label):
        base, slope, resistance_base, resistance_slope, negative_divisor = (
            cls.QA_ROLE_PARAMETERS.get(
                role, (4.55, 0.085, 2.10, 0.09, 30.0)
            )
        )
        expected = base + current * slope
        price_resistance = resistance_base + current * resistance_slope
        step_1 = (fantasy_vote - expected) / price_resistance
        next_appearances = appearances + 1
        step_2 = 0.0
        simulated_fantasy_average = fantasy_vote
        negative_sensitivity = 1.0
        if step_1 < 0:
            negative_sensitivity = 1.0 + current / negative_divisor
            step_1 *= negative_sensitivity
        if appearances and fantasy_average is not None:
            simulated_fantasy_average = (
                float(fantasy_average) * appearances + fantasy_vote
            ) / next_appearances
        if next_appearances >= 5:
            sample_factor = min(1.0, next_appearances / 10)
            step_2 = (
                simulated_fantasy_average - expected
            ) * 0.18 * sample_factor
        raw_qa = max(1.0, min(60.0, current + step_1 + step_2))
        public_qa = cls._fantacalcio_round(raw_qa)
        parachute = cls._parachute(initial, role)
        if parachute is not None:
            public_qa = max(public_qa, parachute)
        public_qa = max(1, min(60, public_qa))
        return {
            "label": label, "base_rating": base_rating,
            "fantasy_vote": fantasy_vote,
            "expected_fantasy_vote": round(expected, 2),
            "price_resistance": round(price_resistance, 2),
            "step_1": round(step_1, 2), "step_2": round(step_2, 2),
            "negative_sensitivity": round(negative_sensitivity, 2),
            "raw_qa": round(raw_qa, 2),
            "projected_qa": public_qa,
            "change": int(public_qa - int(current)),
            "simulated_fantasy_average": round(simulated_fantasy_average, 2),
        }

    @staticmethod
    def _fantacalcio_round(value):
        lower = math.floor(value)
        return lower if value - lower <= 0.50 else math.ceil(value)

    @staticmethod
    def _parachute(initial, role):
        threshold = {"p": 14, "d": 12, "c": 16, "a": 24}.get(role)
        if threshold is None or initial < threshold:
            return None
        return math.floor(initial / 2)

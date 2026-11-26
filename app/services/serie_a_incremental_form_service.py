from datetime import datetime, timezone
import math

from sqlalchemy import text

from app.database.connection import SessionLocal
from app.services.fantacalcio_service import FantacalcioService
from app.services.player_form_service import PlayerFormService
from app.normalization.team_names import same_team


class SerieAIncrementalFormService:
    MODEL_VERSION = "serie_a_incremental_v2_api_coverage"
    QA_SIMULATION_VERSION = "qa_scenarios_v1.3_heuristic"
    # Legacy heuristic scenario parameters, kept for descriptive compatibility.
    # The five values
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

    def __init__(self, form_service=None, snapshot_loader=None):
        self.form = form_service or PlayerFormService()
        self.snapshot_loader = snapshot_loader or self._snapshot

    @staticmethod
    def _snapshot(data_type, season, cutoff):
        # A historical form request must not expose a later FC import, even
        # though these fields are descriptive and never affect form scoring.
        table = FantacalcioService._table_name(data_type)
        db = SessionLocal()
        try:
            rows = db.execute(text(f"""
                SELECT s.*
                FROM {table} s
                WHERE s.run_id = (
                    SELECT id FROM fantacalcio_import_runs
                    WHERE data_type = :data_type AND season = :season
                      AND captured_at < :cutoff
                    ORDER BY captured_at DESC, id DESC LIMIT 1
                )
            """), {
                "data_type": data_type, "season": season,
                "cutoff": datetime.fromtimestamp(cutoff, timezone.utc),
            }).mappings().all()
            return [dict(r) for r in rows]
        finally:
            db.close()

    def rank(self, season, role=None, direction=None, target_date=None):
        if role and role not in self.form.WEIGHTS:
            raise ValueError("Ruolo non valido.")
        if direction not in {None, "rising", "falling"}:
            raise ValueError("Andamento non valido.")
        grouped = self.form._played_rows(
            season, target_date=target_date, competition="Serie A",
        )
        current_rows, previous_rows, latest_rows = [], [], []
        for (player_id, player, team), rows in grouped.items():
            position = rows[0].get("position")
            player_role = self.form._role(position)
            if player_role not in self.form.WEIGHTS or (role and role != player_role):
                continue
            if sum(r.get("minutes") or 0 for r in rows) < self.form.MIN_MINUTES_PER_MATCH:
                continue
            count = rows[0]["_team_match_count"]
            current_rows.append(self.form._metrics(
                player_id, player, team, position, player_role, rows,
                team_match_count=count,
            ))
            before = [r for r in rows if r["_team_match_index"] >= 1]
            previous_rows.append(self.form._metrics(
                player_id, player, team, position, player_role, before,
                team_match_count=max(count - 1, 1),
            ))
            latest_rows.append(self.form._metrics(
                player_id, player, team, position, player_role,
                [r for r in rows if r["_team_match_index"] == 0],
                team_match_count=1,
            ))
        # Rank season-to-date and the last fixture in their own role cohorts.
        # For the incremental change, use a common distribution and only
        # metrics observed both before and after the most recent fixture.
        self.form._score(current_rows)
        self.form._score(latest_rows)
        comparison_current = [dict(r) for r in current_rows]
        comparable_metrics = {}
        for current, previous in zip(comparison_current, previous_rows):
            common = {
                metric for metric in self.form.WEIGHTS[current["role"]]
                if current.get(metric) is not None and previous.get(metric) is not None
            }
            comparable_metrics[id(current)] = common
            comparable_metrics[id(previous)] = common
        self.form._score(
            comparison_current + previous_rows, comparable_metrics=comparable_metrics,
        )
        if not any(r["form_score"] is not None for r in current_rows):
            return []
        cutoff = self.form._cutoff(target_date)
        fc_rows = self.snapshot_loader("statistics", season, cutoff)
        quote_rows = self.snapshot_loader("quotations", season, cutoff)

        def for_player(rows, current):
            return next((
                r for r in rows
                if r.get("player_id") == current["player_id"]
                and same_team(r.get("team_slug") or r.get("team"), current["team"])
                and (not r.get("captured_at") or self.form._timestamp(r["captured_at"]) < cutoff)
            ), {})

        results = []
        for current, previous, latest, comparison in zip(
            current_rows, previous_rows, latest_rows, comparison_current,
        ):
            if current["form_score"] is None:
                continue
            fc, quote = for_player(fc_rows, current), for_player(quote_rows, current)
            delta = (round(comparison["form_score"] - previous["form_score"], 1)
                     if previous["form_score"] is not None and comparison["form_score"] is not None
                     else None)
            movement = (
                "insufficient_data" if delta is None
                else "rising" if delta > 0 else "falling" if delta < 0 else "stable"
            )
            if direction and movement != direction:
                continue
            initial, price = quote.get("classic_initial"), quote.get("classic_current")
            current.update({
                "model_version": self.MODEL_VERSION,
                "serie_a_score": current["form_score"],
                "last_match_score": latest["form_score"],
                "previous_score": previous["form_score"],
                "trend_current_score": comparison["form_score"],
                "previous_confidence": previous["confidence"],
                "trend_delta": delta, "trend": movement,
                "fantacalcio_appearances": fc.get("appearances"),
                "fantacalcio_rating": fc.get("average_rating"),
                "fantasy_average": fc.get("fantasy_average"),
                "qa_initial": initial, "qa_current": price,
                "qa_change": price - initial if price is not None and initial is not None else None,
                "qa_simulation_model": self.QA_SIMULATION_VERSION,
                "qa_scenarios": self._qa_scenarios(quote, fc),
                "qa_scenarios_kind": "heuristic_scenarios_not_form_or_probability",
                "expected_bonus": None,
            })
            results.append(current)
        return sorted(
            results,
            key=lambda r: (r["trend_delta"] if direction else r["serie_a_score"], r["serie_a_score"]),
            reverse=direction != "falling",
        )

    _role = staticmethod(PlayerFormService._role)

    @staticmethod
    def _clamp(value):
        return max(0.0, min(100.0, value))

    @classmethod
    def _rating_score(cls, value):
        return None if value is None else cls._clamp(((float(value) - 5.0) / 5.0) * 100)

    @classmethod
    def _fantasy_score(cls, value):
        return None if value is None else cls._clamp(((float(value) - 5.0) / 15.0) * 100)

    @classmethod
    def _qa_trend_score(cls, value):
        return None if value is None else cls._clamp(50 + float(value) * 20)

    @classmethod
    def _match_score(cls, row, fc=None):
        """Legacy helper: performance only, never an FC-season/future prior.

        Active rankings use role-comparable metrics above. Keep the helper for
        callers of the previous service without its starter/season leakage.
        """
        if row.get("rating") is None:
            return None
        return cls._rating_score(row["rating"])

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

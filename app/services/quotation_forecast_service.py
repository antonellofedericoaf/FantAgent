"""Read-only quotation chronology and an explicitly uncalibrated QA benchmark.

Import order is observable; a football round is not, unless supplied by metadata.
No production probabilities are fitted here and no database writes are performed.
"""
from collections import defaultdict
from datetime import datetime, timezone
import math


class QuotationForecastService:
    @staticmethod
    def timestamp(value):
        if isinstance(value, datetime):
            parsed = value
        else:
            try:
                parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            except (ValueError, TypeError):
                return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def matchday(row):
        # Only actual fields count; dates and import ordinals are never rounds.
        metadata = row.get("import_metadata") or {}
        for source in (row, metadata):
            for field in ("matchday", "source_matchday"):
                value = source.get(field)
                if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                    return value
        return None

    @classmethod
    def transitions(cls, runs, snapshots):
        by_season = defaultdict(list)
        for run in runs:
            by_season[run["season"]].append(run)
        positions = {}
        for season, season_runs in by_season.items():
            season_runs.sort(key=lambda r: (
                cls.timestamp(r["captured_at"]) or datetime.min.replace(tzinfo=timezone.utc),
                r["id"],
            ))
            positions.update({
                (season, r["id"]): index for index, r in enumerate(season_runs)
            })
        run_by_id = {(r["season"], r["id"]): r for r in runs}
        grouped = defaultdict(list)
        for snapshot in snapshots:
            key = (snapshot["season"], snapshot["run_id"])
            if key in positions:
                grouped[(snapshot["season"], snapshot["external_player_id"])].append(snapshot)
        result = []
        for (season, external_id), history in grouped.items():
            history.sort(key=lambda r: (positions[(season, r["run_id"])], r.get("id", 0)))
            for previous, current in zip(history, history[1:]):
                start_run = run_by_id[(season, previous["run_id"])]
                end_run = run_by_id[(season, current["run_id"])]
                start = cls.timestamp(previous.get("captured_at"))
                end = cls.timestamp(current.get("captured_at"))
                start_import = cls.timestamp(start_run["captured_at"])
                end_import = cls.timestamp(end_run["captured_at"])
                from_day = cls.matchday(previous) or cls.matchday(start_run)
                to_day = cls.matchday(current) or cls.matchday(end_run)
                missing = positions[(season, current["run_id"])] - positions[(season, previous["run_id"])] - 1
                flags = []
                if missing:
                    flags.append("missing_player_imports")
                if not previous.get("player_id") or not current.get("player_id"):
                    flags.append("unresolved_identity")
                elif previous["player_id"] != current["player_id"]:
                    flags.append("identity_changed")
                if start is None or end is None or end <= start:
                    flags.append("non_increasing_snapshot_time")
                if start_import is None or end_import is None or end_import <= start_import:
                    flags.append("non_increasing_import_time")
                same_day = bool(start_import and end_import and start_import.date() == end_import.date())
                if same_day:
                    flags.append("same_day_import")
                if from_day is not None and to_day is not None:
                    if to_day == from_day:
                        flags.append("same_matchday")
                    elif to_day != from_day + 1:
                        flags.append("matchday_gap" if to_day > from_day else "matchday_reversal")
                else:
                    flags.append("matchday_unknown")
                qa_from, qa_to = previous.get("classic_current"), current.get("classic_current")
                valid_prices = all(
                    isinstance(v, (int, float)) and math.isfinite(v) and v > 0
                    for v in (qa_from, qa_to)
                )
                if not valid_prices:
                    flags.append("invalid_quotation")
                blocking = set(flags) - {"matchday_unknown"}
                result.append({
                    "season": season, "external_player_id": external_id,
                    "player_id": current.get("player_id"),
                    "from_player_id": previous.get("player_id"),
                    "from_run_id": previous["run_id"], "to_run_id": current["run_id"],
                    "from_captured_at": previous.get("captured_at"),
                    "to_captured_at": current.get("captured_at"),
                    "from_import_captured_at": start_run["captured_at"],
                    "to_import_captured_at": end_run["captured_at"],
                    "from_matchday": from_day, "to_matchday": to_day,
                    "from_qa": qa_from, "to_qa": qa_to,
                    "qa_change": qa_to - qa_from if valid_prices else None,
                    "elapsed_days": (end - start).total_seconds() / 86400 if start and end else None,
                    "missing_imports": missing,
                    "is_round_transition": not blocking and from_day is not None and to_day is not None,
                    "eligible_for_backtest": not blocking,
                    "gap_status": "detected" if missing or "matchday_gap" in flags else (
                        "unknown" if "matchday_unknown" in flags else "none"
                    ),
                    "flags": flags,
                })
        return sorted(result, key=lambda r: (
            cls.timestamp(r["to_import_captured_at"]) or datetime.min.replace(tzinfo=timezone.utc),
            r["season"], r["external_player_id"],
        ))

    @staticmethod
    def coverage(transitions):
        return {
            "observed_transitions": len(transitions),
            "eligible_transitions": sum(t["eligible_for_backtest"] for t in transitions),
            "round_transitions": sum(t["is_round_transition"] for t in transitions),
            "gap_transitions": sum(t["gap_status"] == "detected" for t in transitions),
            "same_day_transitions": sum("same_day_import" in t["flags"] for t in transitions),
            "matchday_known": bool(transitions) and all(
                t["from_matchday"] is not None and t["to_matchday"] is not None for t in transitions
            ),
            "unit": "observed_import_transition",
        }

    @classmethod
    def _observed_at(cls, transition, endpoint):
        # Both import and row acquisition must be available at the origin.
        return max(
            cls.timestamp(transition[f"{endpoint}_import_captured_at"]),
            cls.timestamp(transition[f"{endpoint}_captured_at"]),
        )

    @classmethod
    def backtest(cls, transitions):
        """Last 20% of observed acquisition dates, purged at the forecast origin.

        The candidate simply repeats the previous observed QA change. It is a
        benchmark, not the utility score, a trained model or a calibrated forecast.
        """
        eligible = [t for t in transitions if t["eligible_for_backtest"]]
        dates = sorted({cls._observed_at(t, "to").date() for t in eligible})
        report = {
            "status": "insufficient_history",
            "candidate": "previous_observed_qa_change",
            "baseline": "unchanged_qa",
            "split": "chronological_last_20_percent_acquisition_dates",
            "calibrated": False,
            "eligible_transitions": len(eligible),
            "distinct_target_dates": len(dates),
            "coverage": cls.coverage(transitions),
        }
        if len(dates) < 3:
            return report
        cutoff_date = dates[max(2, int(len(dates) * 0.8))]
        holdout = [
            t for t in eligible
            if cls._observed_at(t, "to").date() >= cutoff_date
        ]
        origin = min(cls._observed_at(t, "from") for t in holdout)
        training = [t for t in eligible if cls._observed_at(t, "to") <= origin]
        if not training:
            return report
        by_player = defaultdict(list)
        for t in training:
            by_player[(t["season"], t["external_player_id"], t["player_id"])].append(t)
        candidate_errors, baseline_errors = [], []
        previous_available = 0
        for target in holdout:
            history = [
                t for t in by_player[(target["season"], target["external_player_id"], target["player_id"])]
                if cls.timestamp(t["to_captured_at"]) <= cls.timestamp(target["from_captured_at"])
            ]
            delta = history[-1]["qa_change"] if history else 0
            previous_available += bool(history)
            prediction = max(1, target["from_qa"] + delta)
            candidate_errors.append(abs(target["to_qa"] - prediction))
            baseline_errors.append(abs(target["qa_change"]))
        n = len(holdout)
        return {
            **report, "status": "evaluated", "training_transitions": len(training),
            "holdout_transitions": n, "holdout_from_date": cutoff_date.isoformat(),
            "training_observed_through": max(
                cls._observed_at(t, "to") for t in training
            ).isoformat(),
            "holdout_origin": origin.isoformat(),
            "previous_change_coverage": previous_available / n,
            "holdout_mode": "fixed_training_history",
            "candidate_mae": round(sum(candidate_errors) / n, 4),
            "unchanged_qa_mae": round(sum(baseline_errors) / n, 4),
            "candidate_beats_baseline": sum(candidate_errors) < sum(baseline_errors),
            "limitations": [
                "Import intervals are not necessarily football rounds.",
                "Fixed momentum benchmark; production heuristic is not validated by this test.",
                "No historical minutes, ratings or availability are reconstructed.",
            ],
        }

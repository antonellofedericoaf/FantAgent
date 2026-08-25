from datetime import datetime

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    Match,
    Player,
    PredictionEvaluation,
    PredictionRun,
    StarterPrediction,
    Team,
)


class PredictionEvaluationService:

    def dashboard(
        self,
        team_name=None,
        season=None,
        model_version=None,
        last=None,
    ):
        db = SessionLocal()
        try:
            query = (
                db.query(
                    PredictionEvaluation,
                    PredictionRun,
                    Team,
                    Match,
                )
                .join(
                    PredictionRun,
                    PredictionRun.id
                    == PredictionEvaluation.prediction_run_id,
                )
                .join(Team, Team.id == PredictionRun.team_id)
                .join(
                    Match,
                    Match.id == PredictionEvaluation.target_match_id,
                )
            )
            if team_name:
                query = query.filter(
                    Team.name.ilike(f"%{team_name}%")
                )
            if season:
                query = query.filter(
                    PredictionRun.season == season
                )
            if model_version:
                query = query.filter(
                    PredictionRun.model_version == model_version
                )
            rows = query.order_by(
                PredictionEvaluation.evaluated_at.desc()
            ).all()
            if last is not None:
                rows = rows[:last]

            records = [
                {
                    "run_id": evaluation.prediction_run_id,
                    "team": team.name,
                    "season": run.season,
                    "model_version": run.model_version,
                    "match": (
                        f"{match.home_team} - {match.away_team}"
                    ),
                    "date": match.date,
                    "predictions": evaluation.predictions,
                    "evaluated": evaluation.evaluated,
                    "coverage": evaluation.coverage,
                    "accuracy": evaluation.accuracy,
                    "brier_score": evaluation.brier_score,
                }
                for evaluation, run, team, match in rows
            ]
            return {
                "summary": self._aggregate(records),
                "runs": records,
            }
        finally:
            db.close()

    def compare_models(
        self,
        team_name=None,
        season=None,
        baseline=None,
        candidate=None,
    ):
        db = SessionLocal()
        try:
            query = (
                db.query(
                    PredictionEvaluation,
                    PredictionRun,
                    Team,
                    Match,
                )
                .join(
                    PredictionRun,
                    PredictionRun.id
                    == PredictionEvaluation.prediction_run_id,
                )
                .join(Team, Team.id == PredictionRun.team_id)
                .join(
                    Match,
                    Match.id == PredictionEvaluation.target_match_id,
                )
                .filter(PredictionEvaluation.evaluated > 0)
            )
            if team_name:
                query = query.filter(
                    Team.name.ilike(f"%{team_name}%")
                )
            if season:
                query = query.filter(
                    PredictionRun.season == season
                )
            versions = [
                version
                for version in (baseline, candidate)
                if version
            ]
            if versions:
                query = query.filter(
                    PredictionRun.model_version.in_(versions)
                )

            rows = query.order_by(
                PredictionEvaluation.evaluated_at.desc()
            ).all()
            records = []
            seen = set()
            for evaluation, run, team, match in rows:
                key = (run.model_version, match.id)
                if key in seen:
                    continue
                seen.add(key)
                records.append({
                    "run_id": run.id,
                    "target_match_id": match.id,
                    "model_version": run.model_version,
                    "team": team.name,
                    "match": (
                        f"{match.home_team} - {match.away_team}"
                    ),
                    "date": match.date,
                    "predictions": evaluation.predictions,
                    "evaluated": evaluation.evaluated,
                    "accuracy": evaluation.accuracy,
                    "brier_score": evaluation.brier_score,
                })
            return self._compare_records(
                records,
                baseline=baseline,
                candidate=candidate,
            )
        finally:
            db.close()

    def evaluate(self, run_id, save=True):
        db = SessionLocal()
        try:
            run = (
                db.query(PredictionRun)
                .filter(PredictionRun.id == run_id)
                .first()
            )
            if run is None:
                raise ValueError(
                    f"Run non trovato: {run_id}"
                )
            if run.target_match_id is None:
                raise ValueError(
                    "Il run non ha una partita bersaglio."
                )

            predictions = (
                db.query(StarterPrediction, Player)
                .join(
                    Player,
                    Player.id
                    == StarterPrediction.player_id,
                )
                .filter(
                    StarterPrediction.prediction_run_id
                    == run.id
                )
                .all()
            )
            appearances = {
                appearance.player_id: appearance
                for appearance in (
                    db.query(Appearance)
                    .filter(
                        Appearance.match_id
                        == run.target_match_id
                    )
                    .all()
                )
            }
            details = []

            for prediction, player in predictions:
                appearance = appearances.get(player.id)
                if appearance is None:
                    continue

                actual = bool(
                    appearance.played
                    and appearance.starter
                )
                probability = prediction.probability / 100
                details.append({
                    "player": player.name,
                    "probability": prediction.probability,
                    "predicted_starter": probability >= 0.5,
                    "actual_starter": actual,
                    "squared_error": (
                        probability - int(actual)
                    ) ** 2,
                })

            metrics = self._metrics(
                details,
                len(predictions),
            )
            result = {
                "run_id": run.id,
                "target_match_id": run.target_match_id,
                "model_version": run.model_version,
                **metrics,
                "details": details,
            }
            if save:
                self._save(db, run, metrics)
            return result
        finally:
            db.close()

    def ready(
        self,
        team_name=None,
        season=None,
        minimum_appearances=11,
        include_evaluated=False,
    ):
        db = SessionLocal()
        try:
            query = (
                db.query(PredictionRun, Team, Match)
                .join(Team, Team.id == PredictionRun.team_id)
                .join(
                    Match,
                    Match.id == PredictionRun.target_match_id,
                )
                .filter(Match.status == "completed")
            )
            if team_name:
                query = query.filter(
                    Team.name.ilike(
                        f"%{team_name}%"
                    )
                )
            if season:
                query = query.filter(
                    PredictionRun.season == season
                )

            evaluated_ids = {
                row[0]
                for row in db.query(
                    PredictionEvaluation.prediction_run_id
                ).all()
            }
            rows = []
            for run, team, match in query.order_by(
                PredictionRun.generated_at
            ).all():
                already_evaluated = (
                    run.id in evaluated_ids
                )
                if already_evaluated and not include_evaluated:
                    continue
                appearances = (
                    db.query(Appearance)
                    .filter(
                        Appearance.match_id == match.id
                    )
                    .count()
                )
                starters = (
                    db.query(Appearance)
                    .filter(
                        Appearance.match_id == match.id,
                        Appearance.played.is_(True),
                        Appearance.starter.is_(True),
                    )
                    .count()
                )
                minimum_starters = min(
                    11,
                    minimum_appearances,
                )
                if (
                    appearances < minimum_appearances
                    or starters < minimum_starters
                ):
                    continue
                rows.append({
                    "run_id": run.id,
                    "team": team.name,
                    "season": run.season,
                    "match_id": match.id,
                    "external_match_id": match.external_id,
                    "match": (
                        f"{match.home_team} - "
                        f"{match.away_team}"
                    ),
                    "date": match.date,
                    "appearances": appearances,
                    "starters": starters,
                    "already_evaluated": already_evaluated,
                })
            return rows
        finally:
            db.close()

    def evaluate_ready(
        self,
        team_name=None,
        season=None,
        minimum_appearances=11,
        force=False,
    ):
        ready = self.ready(
            team_name=team_name,
            season=season,
            minimum_appearances=minimum_appearances,
            include_evaluated=force,
        )
        results = []
        for row in ready:
            result = self.evaluate(
                row["run_id"],
                save=True,
            )
            results.append({
                **row,
                "coverage": result["coverage"],
                "accuracy": result["accuracy"],
                "brier_score": result["brier_score"],
            })
        return results

    @staticmethod
    def _save(db, run, metrics):
        evaluation = (
            db.query(PredictionEvaluation)
            .filter(
                PredictionEvaluation.prediction_run_id
                == run.id
            )
            .first()
        )
        if evaluation is None:
            evaluation = PredictionEvaluation(
                prediction_run_id=run.id,
                target_match_id=run.target_match_id,
            )
            db.add(evaluation)

        evaluation.predictions = metrics["predictions"]
        evaluation.evaluated = metrics["evaluated"]
        evaluation.coverage = metrics["coverage"]
        evaluation.accuracy = metrics["accuracy"]
        evaluation.brier_score = metrics["brier_score"]
        evaluation.evaluated_at = datetime.utcnow()
        db.commit()

    @staticmethod
    def _metrics(details, total):
        evaluated = len(details)
        return {
            "predictions": total,
            "evaluated": evaluated,
            "coverage": round(
                evaluated / total * 100,
                1,
            ) if total else 0,
            "accuracy": round(
                sum(
                    row["predicted_starter"]
                    == row["actual_starter"]
                    for row in details
                ) / evaluated * 100,
                1,
            ) if evaluated else None,
            "brier_score": round(
                sum(
                    row["squared_error"]
                    for row in details
                ) / evaluated,
                4,
            ) if evaluated else None,
        }

    @staticmethod
    def _aggregate(rows):
        predictions = sum(
            row["predictions"] for row in rows
        )
        evaluated = sum(row["evaluated"] for row in rows)
        accuracy_rows = [
            row for row in rows
            if row["accuracy"] is not None
            and row["evaluated"]
        ]
        brier_rows = [
            row for row in rows
            if row["brier_score"] is not None
            and row["evaluated"]
        ]
        accuracy_total = sum(
            row["evaluated"] for row in accuracy_rows
        )
        brier_total = sum(
            row["evaluated"] for row in brier_rows
        )
        return {
            "runs": len(rows),
            "predictions": predictions,
            "evaluated": evaluated,
            "coverage": round(
                evaluated / predictions * 100,
                1,
            ) if predictions else 0,
            "accuracy": round(
                sum(
                    row["accuracy"] * row["evaluated"]
                    for row in accuracy_rows
                ) / accuracy_total,
                1,
            ) if accuracy_total else None,
            "brier_score": round(
                sum(
                    row["brier_score"] * row["evaluated"]
                    for row in brier_rows
                ) / brier_total,
                4,
            ) if brier_total else None,
        }

    @classmethod
    def _compare_records(
        cls,
        rows,
        baseline=None,
        candidate=None,
    ):
        versions = sorted({
            row["model_version"] for row in rows
        })
        requested = [
            version
            for version in (baseline, candidate)
            if version
        ]
        if requested:
            versions = list(dict.fromkeys(requested))

        targets_by_version = {
            version: {
                row["target_match_id"]
                for row in rows
                if row["model_version"] == version
            }
            for version in versions
        }
        common_targets = (
            set.intersection(*targets_by_version.values())
            if len(versions) >= 2
            and all(targets_by_version.values())
            else set()
        )
        comparable = [
            row for row in rows
            if row["model_version"] in versions
            and row["target_match_id"] in common_targets
        ]
        models = []
        for version in versions:
            model_rows = [
                row for row in comparable
                if row["model_version"] == version
            ]
            metrics = cls._aggregate(model_rows)
            models.append({
                "model_version": version,
                **metrics,
            })

        winner = None
        eligible = [
            row for row in models
            if row["brier_score"] is not None
        ]
        if len(eligible) >= 2:
            winner = min(
                eligible,
                key=lambda row: row["brier_score"],
            )["model_version"]
        return {
            "versions": versions,
            "common_matches": len(common_targets),
            "comparable": len(versions) >= 2
            and bool(common_targets),
            "winner_by_brier": winner,
            "models": models,
            "runs": comparable,
        }

from datetime import datetime, timedelta, timezone

from app.analysis.starter_probability import (
    StarterProbabilityEngine,
)
from app.database.connection import SessionLocal
from app.database.models import Match, PredictionRun, Team
from app.services.starter_prediction_service import (
    StarterPredictionService,
)


class PredictionSnapshotService:

    def ready(
        self,
        team_name=None,
        season=None,
        within_hours=72,
        competition_scope="club",
        now=None,
    ):
        now = now or datetime.utcnow()
        deadline = now + timedelta(hours=within_hours)
        db = SessionLocal()
        try:
            query = db.query(Match).filter(
                Match.status == "scheduled",
                Match.kickoff_at.isnot(None),
            )
            if season:
                query = query.filter(
                    Match.football_season == season
                )
            if competition_scope != "all":
                query = query.filter(
                    Match.competition_scope
                    == competition_scope
                )
            if team_name:
                query = query.filter(
                    Match.home_team.ilike(f"%{team_name}%")
                    | Match.away_team.ilike(f"%{team_name}%")
                )

            teams = db.query(Team).all()
            teams_by_name = {
                team.name.casefold(): team for team in teams
            }
            model_version = (
                StarterProbabilityEngine.MODEL_VERSION
            )
            rows = []
            for match in query.order_by(
                Match.kickoff_at.asc()
            ).all():
                kickoff = self._kickoff(match.kickoff_at)
                if (
                    kickoff is None
                    or kickoff < now
                    or kickoff > deadline
                ):
                    continue
                for match_team in (
                    match.home_team,
                    match.away_team,
                ):
                    team = self._resolve_team(
                        match_team,
                        teams,
                        teams_by_name,
                    )
                    if team is None:
                        continue
                    if (
                        team_name
                        and team_name.casefold()
                        not in team.name.casefold()
                    ):
                        continue
                    existing = (
                        db.query(PredictionRun.id)
                        .filter(
                            PredictionRun.team_id == team.id,
                            PredictionRun.target_match_id
                            == match.id,
                            PredictionRun.model_version
                            == model_version,
                        )
                        .first()
                    )
                    rows.append({
                        "team": team.name,
                        "season": (
                            season or match.football_season
                        ),
                        "match_id": match.id,
                        "external_match_id": match.external_id,
                        "match": (
                            f"{match.home_team} - "
                            f"{match.away_team}"
                        ),
                        "kickoff_at": match.kickoff_at,
                        "model_version": model_version,
                        "status": (
                            "already_exists"
                            if existing
                            else "ready"
                        ),
                    })
            return rows
        finally:
            db.close()

    def generate_ready(
        self,
        team_name=None,
        season=None,
        within_hours=72,
        competition_scope="club",
    ):
        rows = self.ready(
            team_name=team_name,
            season=season,
            within_hours=within_hours,
            competition_scope=competition_scope,
        )
        for row in rows:
            if row["status"] != "ready":
                continue
            try:
                predictions = StarterPredictionService().predict(
                    team_name=row["team"],
                    season=row["season"],
                    competition_scope=competition_scope,
                    include_no_data=True,
                    save_snapshot=True,
                    target_external_match_id=(
                        row["external_match_id"]
                    ),
                )
                row["status"] = "created"
                row["predictions"] = len(predictions)
            except (ValueError, RuntimeError) as error:
                row["status"] = "failed"
                row["error"] = str(error)
        return rows

    @staticmethod
    def _kickoff(value):
        if not value:
            return None
        normalized = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(normalized)
        except ValueError:
            return None
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(
                timezone.utc
            ).replace(tzinfo=None)
        return parsed

    @staticmethod
    def _resolve_team(
        match_team,
        teams,
        teams_by_name=None,
    ):
        normalized = (match_team or "").casefold().strip()
        teams_by_name = teams_by_name or {
            team.name.casefold(): team for team in teams
        }
        exact = teams_by_name.get(normalized)
        if exact is not None:
            return exact
        candidates = [
            team for team in teams
            if normalized.startswith(
                f"{team.name.casefold()} ("
            )
        ]
        return candidates[0] if len(candidates) == 1 else None

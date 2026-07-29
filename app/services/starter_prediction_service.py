from collections import defaultdict

from app.analysis.starter_probability import (
    StarterProbabilityEngine,
)
from app.database.connection import SessionLocal
from app.database.models import Player, Team
from app.database.models import Match
from app.database.repositories import (
    PlayerInjuryRepository,
    StarterPredictionRepository,
)
from app.services.match_query_service import MatchQueryService


class StarterPredictionService:

    def predict(
        self,
        team_name,
        season=None,
        official_only=False,
        friendlies_only=False,
        competition_scope="club",
        position=None,
        include_no_data=False,
        save_snapshot=False,
        target_external_match_id=None,
        limit=None,
    ):
        match_rows = MatchQueryService().find(
            team_name=team_name,
            season=season,
            official_only=official_only,
            friendlies_only=friendlies_only,
            competition_scope=competition_scope,
        )
        grouped = defaultdict(list)
        for row in match_rows:
            grouped[row["player"]].append(row)

        db = SessionLocal()
        try:
            target_match = None
            if target_external_match_id:
                target_match = (
                    db.query(Match)
                    .filter(
                        Match.external_id
                        == target_external_match_id
                    )
                    .first()
                )
                if target_match is None:
                    raise ValueError(
                        "Partita bersaglio non trovata: "
                        f"{target_external_match_id}"
                    )

            players = (
                db.query(Player)
                .join(Team, Player.team_id == Team.id)
                .filter(
                    Team.name.ilike(team_name),
                    Player.status == "ACTIVE",
                    Player.external_source == "diretta",
                )
                .all()
            )
            statuses = PlayerInjuryRepository(
                db
            ).current_statuses(
                team_name,
                on_date=(
                    target_match.kickoff_at[:10]
                    if (
                        target_match
                        and target_match.kickoff_at
                    )
                    else None
                ),
            )
        finally:
            db.close()

        engine = StarterProbabilityEngine()
        predictions = []

        for player in players:
            if position and player.position != position:
                continue

            verified = statuses.get(player.name)
            current_status = (
                verified["status"]
                if verified
                else "active"
            )
            player_rows = grouped.get(player.name, [])

            if (
                not player_rows
                and current_status == "active"
                and not include_no_data
            ):
                continue

            result = engine.calculate(
                player_rows,
                current_status=current_status,
            )
            predictions.append({
                "player_id": player.id,
                "player": player.name,
                "position": player.position,
                "current_status": current_status,
                "status_source": (
                    "injury_history"
                    if verified
                    else "unverified"
                ),
                "availability_date": (
                    verified["reference_date"]
                    if verified
                    else None
                ),
                **result,
            })

        predictions.sort(
            key=lambda row: (
                row["starter_probability"],
                row["confidence"],
                row["player"],
            ),
            reverse=True,
        )
        selected = (
            predictions[:limit]
            if limit
            else predictions
        )

        if save_snapshot:
            db = SessionLocal()
            try:
                StarterPredictionRepository(db).save_all(
                    predictions,
                    team_name=team_name,
                    season=season,
                    competition_scope=competition_scope,
                    model_version=(
                        StarterProbabilityEngine.MODEL_VERSION
                    ),
                    target_external_match_id=(
                        target_external_match_id
                    ),
                )
            finally:
                db.close()

        return selected

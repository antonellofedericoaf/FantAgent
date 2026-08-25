from app.database.connection import SessionLocal
from app.database.models import Player, PlayerInjury, Team
from app.normalization.season import (
    football_season_date_range,
)


class InjuryRetentionService:

    def prune(
        self,
        season,
        include_previous=False,
        team_name=None,
        apply=False,
    ):
        from_date, to_date = football_season_date_range(
            season
        )
        if include_previous:
            start_year = int(season[:4]) - 1
            from_date, _ = football_season_date_range(
                f"{start_year}-{start_year + 1}"
            )

        db = SessionLocal()
        try:
            query = (
                db.query(PlayerInjury, Player, Team)
                .join(
                    Player,
                    Player.id == PlayerInjury.player_id,
                )
                .join(Team, Team.id == Player.team_id)
                .filter(
                    (
                        PlayerInjury.end_date.isnot(None)
                        & (PlayerInjury.end_date < from_date)
                    )
                    | (PlayerInjury.start_date > to_date)
                )
            )
            if team_name:
                query = query.filter(
                    Team.name.ilike(f"%{team_name}%")
                )
            records = query.all()
            by_team = {}
            for injury, _, team in records:
                by_team[team.name] = (
                    by_team.get(team.name, 0) + 1
                )

            if apply and records:
                ids = [injury.id for injury, _, _ in records]
                (
                    db.query(PlayerInjury)
                    .filter(PlayerInjury.id.in_(ids))
                    .delete(synchronize_session=False)
                )
                db.commit()

            return {
                "mode": "apply" if apply else "preview",
                "season": season,
                "include_previous": include_previous,
                "from_date": from_date,
                "to_date": to_date,
                "removed": len(records) if apply else 0,
                "would_remove": (
                    0 if apply else len(records)
                ),
                "teams": [
                    {"team": team, "events": count}
                    for team, count in sorted(
                        by_team.items()
                    )
                ],
            }
        finally:
            db.close()

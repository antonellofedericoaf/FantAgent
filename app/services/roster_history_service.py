from app.database.connection import SessionLocal
from app.database.models import (
    Player,
    PlayerTeamMembership,
    Team,
)


class RosterHistoryService:

    def find(
        self,
        team_name,
        player_name=None,
        active_only=False,
    ):
        db = SessionLocal()
        try:
            query = (
                db.query(
                    Player,
                    Team,
                    PlayerTeamMembership,
                )
                .join(
                    Player,
                    Player.id
                    == PlayerTeamMembership.player_id,
                )
                .join(
                    Team,
                    Team.id
                    == PlayerTeamMembership.team_id,
                )
                .filter(Team.name.ilike(team_name))
            )

            if player_name:
                query = query.filter(
                    Player.name.ilike(
                        f"%{player_name}%"
                    )
                )

            if active_only:
                query = query.filter(
                    PlayerTeamMembership.is_active.is_(True)
                )

            records = (
                query.order_by(
                    PlayerTeamMembership.is_active.desc(),
                    PlayerTeamMembership.first_seen_on.desc(),
                    Player.name,
                )
                .all()
            )

            return [
                {
                    "player": player.name,
                    "team": team.name,
                    "source": membership.source,
                    "first_seen_on": (
                        membership.first_seen_on.isoformat()
                    ),
                    "last_seen_on": (
                        membership.last_seen_on.isoformat()
                        if membership.last_seen_on
                        else None
                    ),
                    "active": membership.is_active,
                    "transfer_type": membership.transfer_type,
                }
                for player, team, membership in records
            ]
        finally:
            db.close()

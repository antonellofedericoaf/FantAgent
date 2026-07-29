from datetime import date

from app.database.connection import SessionLocal
from app.database.repositories import PlayerInjuryRepository


class PlayerInjuryService:

    def find(
        self,
        team_name,
        player_name=None,
        active_only=False,
    ):
        db = SessionLocal()
        try:
            records = PlayerInjuryRepository(db).find(
                team_name,
                player_name,
            )
            today = date.today()
            rows = []

            for team, player, injury in records:
                start = date.fromisoformat(
                    injury.start_date
                )
                end = (
                    date.fromisoformat(injury.end_date)
                    if injury.end_date
                    else None
                )
                is_active = (
                    start <= today
                    and (end is None or end >= today)
                )

                if active_only and not is_active:
                    continue

                rows.append({
                    "team": team.name,
                    "player": player.name,
                    "start_date": injury.start_date,
                    "end_date": injury.end_date,
                    "injury_type": injury.injury_type,
                    "days": (
                        (end - start).days + 1
                        if end
                        else (today - start).days + 1
                    ),
                    "active": is_active,
                    "source": injury.source,
                })

            return rows
        finally:
            db.close()

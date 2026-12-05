from datetime import date, datetime

from app.database.connection import SessionLocal
from app.database.models import Player, Team
from app.database.repositories import (
    PlayerAvailabilityRepository,
)
from app.services.api_football_availability_service import ApiFootballAvailabilityService
from app.models.availability import (
    STATUS_PRIORITY,
    normalize_availability_status,
)


class PlayerAvailabilityService:

    def add(
        self,
        team_name,
        player_name,
        status,
        start_date,
        end_date=None,
        reason=None,
        source="manual",
    ):
        status = normalize_availability_status(status)
        start_date = self._date(start_date, "from_date")
        end_date = (
            self._date(end_date, "to_date")
            if end_date
            else None
        )
        if end_date and end_date < start_date:
            raise ValueError(
                "La data finale precede quella iniziale."
            )

        db = SessionLocal()
        try:
            players = (
                db.query(Player)
                .join(Team, Player.team_id == Team.id)
                .filter(
                    Team.name.ilike(team_name),
                    Player.name.ilike(
                        f"%{player_name}%"
                    ),
                    Player.status == "ACTIVE",
                )
                .all()
            )
            if not players:
                raise ValueError(
                    "Giocatore attivo non trovato."
                )
            if len(players) > 1:
                names = ", ".join(
                    player.name for player in players
                )
                raise ValueError(
                    "Nome ambiguo. Corrispondenze: "
                    f"{names}"
                )

            event, inserted = (
                PlayerAvailabilityRepository(db).save(
                    player_id=players[0].id,
                    status=status,
                    start_date=start_date,
                    end_date=end_date,
                    reason=reason,
                    source=source,
                )
            )
            return {
                "id": event.id,
                "player": players[0].name,
                "status": event.status,
                "reason": event.reason,
                "start_date": event.start_date,
                "end_date": event.end_date,
                "source": event.source,
                "inserted": inserted,
            }
        finally:
            db.close()

    def find(
        self,
        team_name,
        player_name=None,
        active_only=False,
        on_date=None,
    ):
        reference_date = (
            self._date(on_date, "on_date")
            if on_date
            else date.today().isoformat()
        )
        db = SessionLocal()
        try:
            rows = PlayerAvailabilityRepository(db).find(
                team_name,
                player_name=player_name,
                active_on=(
                    reference_date if active_only else None
                ),
            )
            return [
                {
                    "player": player.name,
                    "status": event.status,
                    "reason": event.reason,
                    "start_date": event.start_date,
                    "end_date": event.end_date,
                    "source": event.source,
                    "active": (
                        event.start_date <= reference_date
                        and (
                            event.end_date is None
                            or event.end_date >= reference_date
                        )
                    ),
                }
                for _, player, event in rows
            ]
        finally:
            db.close()

    def current_statuses(self, team_name, on_date=None):
        db = SessionLocal()
        try:
            injuries = ApiFootballAvailabilityService(db.get_bind()).current_statuses(team_name, on_date=on_date)
            events = PlayerAvailabilityRepository(
                db
            ).current_statuses(team_name, on_date=on_date)
        finally:
            db.close()

        merged = dict(injuries)
        for player, event in events.items():
            current = merged.get(player)
            if (
                current is None
                or STATUS_PRIORITY.get(
                    event["status"],
                    0,
                )
                > STATUS_PRIORITY.get(
                    current["status"],
                    0,
                )
            ):
                merged[player] = event
        return merged

    @staticmethod
    def _date(value, label):
        try:
            return datetime.strptime(
                value,
                "%Y-%m-%d",
            ).date().isoformat()
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"{label} deve usare il formato YYYY-MM-DD."
            ) from exc

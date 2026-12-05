from datetime import datetime

from app.database.connection import SessionLocal
from app.database.models import (
    Player,
    PlayerExternalIdentity,
    Team,
)


class DataFreshnessService:

    def check(
        self,
        team_names,
        max_age_days=7,
        now=None,
    ):
        now = now or datetime.utcnow()
        names = sorted({
            name.strip()
            for name in (team_names or [])
            if name and name.strip()
        })
        rows = [
            self._team(name, max_age_days, now)
            for name in names
        ]
        return {
            "checked_at": now.isoformat(),
            "max_age_days": max_age_days,
            "teams": rows,
            "fresh": all(
                row["status"] != "stale"
                for row in rows
            ),
            "blocking_teams": [
                row["team"]
                for row in rows
                if row["status"] == "stale"
            ],
        }

    def _team(self, team_name, max_age_days, now):
        db = SessionLocal()
        try:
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
            player_ids = [player.id for player in players]
            last_seen = []
            if player_ids:
                last_seen = [
                    row[0]
                    for row in (
                        db.query(
                            PlayerExternalIdentity.last_seen_at
                        )
                        .filter(
                            PlayerExternalIdentity.player_id.in_(
                                player_ids
                            ),
                            PlayerExternalIdentity.source
                            == "diretta",
                        )
                        .all()
                    )
                    if row[0] is not None
                ]
        finally:
            db.close()

        roster_checked_at = max(last_seen) if last_seen else None
        from app.services.api_football_availability_service import ApiFootballAvailabilityService
        availability = ApiFootballAvailabilityService().current_statuses(team_name)
        injury_checks = [
            availability[player.name]["checked_at"].replace(tzinfo=None)
            for player in players if player.name in availability
        ]
        oldest_injury_check = (
            min(injury_checks) if injury_checks else None
        )
        roster_age = self._age_days(roster_checked_at, now)
        injury_age = self._age_days(
            oldest_injury_check,
            now,
        )
        coverage = (
            round(len(injury_checks) / len(players) * 100, 1)
            if players
            else 0.0
        )

        blocking = []
        warnings = []
        if not players:
            blocking.append("rosa Diretta attiva assente")
        elif roster_checked_at is None:
            blocking.append("data raccolta rosa assente")
        elif roster_age > max_age_days:
            blocking.append(
                f"rosa non aggiornata da {roster_age} giorni"
            )

        if players and coverage < 100:
            blocking.append(
                "controllo infortuni incompleto "
                f"({coverage}%)"
            )
        elif injury_age is not None and injury_age > max_age_days:
            blocking.append(
                "infortuni non aggiornati da almeno "
                f"{injury_age} giorni"
            )

        if players and len(last_seen) < len(players):
            warnings.append(
                "alcune identità esterne non hanno timestamp"
            )

        return {
            "team": team_name,
            "status": "stale" if blocking else (
                "warning" if warnings else "fresh"
            ),
            "roster_players": len(players),
            "roster_checked_at": roster_checked_at,
            "roster_age_days": roster_age,
            "injuries_checked": len(injury_checks),
            "injury_coverage": coverage,
            "oldest_injury_check": oldest_injury_check,
            "injury_age_days": injury_age,
            "blocking_reasons": blocking,
            "warnings": warnings,
        }

    @staticmethod
    def _age_days(value, now):
        if value is None:
            return None
        return max(0, (now - value).days)

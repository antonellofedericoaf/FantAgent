from datetime import date, datetime, timedelta

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    Match,
    Player,
    Team,
)
from app.normalization.season import parse_diretta_date
from app.services.fixture_service import FixtureService


class ScheduleLoadService:

    def analyze(
        self,
        team_name,
        target_external_match_id=None,
        season=None,
    ):
        db = SessionLocal()
        try:
            target = self._target_match(
                db,
                team_name,
                target_external_match_id,
                season,
            )
            target_date = self._match_date(target)
            if target_date is None:
                raise ValueError(
                    "La partita bersaglio non ha una data valida."
                )

            completed = (
                db.query(Match)
                .filter(
                    Match.status == "completed",
                    (
                        Match.home_team.ilike(
                            f"%{team_name}%"
                        )
                        | Match.away_team.ilike(
                            f"%{team_name}%"
                        )
                    ),
                )
                .all()
            )
            previous = sorted(
                (
                    (self._match_date(match), match)
                    for match in completed
                    if (
                        self._match_date(match)
                        and self._match_date(match)
                        < target_date
                    )
                ),
                key=lambda item: item[0],
                reverse=True,
            )
            previous_7 = [
                match
                for match_date, match in previous
                if match_date >= target_date - timedelta(days=7)
            ]
            previous_14 = [
                match
                for match_date, match in previous
                if match_date >= target_date - timedelta(days=14)
            ]
            last_date = previous[0][0] if previous else None
            rest_days = (
                (target_date - last_date).days
                if last_date
                else None
            )
            team_risk = self._team_risk(
                rest_days,
                len(previous_7),
                len(previous_14),
            )
            player_loads = self._player_loads(
                db,
                team_name,
                target_date,
                rest_days,
            )

            return {
                "team": team_name,
                "target_match_id": target.external_id,
                "target_date": target_date.isoformat(),
                "last_match_date": (
                    last_date.isoformat()
                    if last_date
                    else None
                ),
                "rest_days": rest_days,
                "matches_last_7_days": len(previous_7),
                "matches_last_14_days": len(previous_14),
                "team_rotation_risk": team_risk,
                "players": player_loads,
            }
        finally:
            db.close()

    @staticmethod
    def _target_match(
        db,
        team_name,
        external_id,
        season,
    ):
        if external_id:
            target = (
                db.query(Match)
                .filter(Match.external_id == external_id)
                .first()
            )
        else:
            fixtures = FixtureService().find(
                team_name=team_name,
                season=season,
                limit=1,
            )
            target = (
                db.query(Match)
                .filter(
                    Match.external_id
                    == fixtures[0]["external_match_id"]
                )
                .first()
                if fixtures
                else None
            )

        if target is None:
            raise ValueError(
                "Partita bersaglio non trovata."
            )
        return target

    @staticmethod
    def _match_date(match):
        if match.kickoff_at:
            try:
                return datetime.fromisoformat(
                    match.kickoff_at.replace(
                        "Z",
                        "+00:00",
                    )
                ).date()
            except ValueError:
                pass
        return parse_diretta_date(match.date)

    @classmethod
    def _player_loads(
        cls,
        db,
        team_name,
        target_date,
        rest_days,
    ):
        rows = (
            db.query(Player, Match, Appearance)
            .join(
                Appearance,
                Appearance.player_id == Player.id,
            )
            .join(Match, Match.id == Appearance.match_id)
            .join(Team, Team.id == Player.team_id)
            .filter(
                Team.name.ilike(team_name),
                Player.status == "ACTIVE",
                Match.status == "completed",
                (
                    Match.home_team.ilike(
                        f"%{team_name}%"
                    )
                    | Match.away_team.ilike(
                        f"%{team_name}%"
                    )
                ),
            )
            .all()
        )
        grouped = {}

        for player, match, appearance in rows:
            match_date = cls._match_date(match)
            if (
                not match_date
                or match_date >= target_date
                or match_date
                < target_date - timedelta(days=14)
            ):
                continue

            load = grouped.setdefault(
                player.id,
                {
                    "player_id": player.id,
                    "player": player.name,
                    "position": player.position,
                    "minutes_last_7_days": 0,
                    "minutes_last_14_days": 0,
                    "starts_last_7_days": 0,
                    "starts_last_14_days": 0,
                },
            )
            minutes = appearance.minutes or 0
            load["minutes_last_14_days"] += minutes
            load["starts_last_14_days"] += (
                appearance.starter is True
            )
            if match_date >= target_date - timedelta(days=7):
                load["minutes_last_7_days"] += minutes
                load["starts_last_7_days"] += (
                    appearance.starter is True
                )

        players = (
            db.query(Player)
            .join(Team, Team.id == Player.team_id)
            .filter(
                Team.name.ilike(team_name),
                Player.status == "ACTIVE",
                Player.external_source == "diretta",
            )
            .all()
        )
        results = []
        for player in players:
            load = grouped.get(
                player.id,
                {
                    "player_id": player.id,
                    "player": player.name,
                    "position": player.position,
                    "minutes_last_7_days": 0,
                    "minutes_last_14_days": 0,
                    "starts_last_7_days": 0,
                    "starts_last_14_days": 0,
                },
            )
            load["rotation_risk"] = cls._player_risk(
                load["minutes_last_7_days"],
                load["minutes_last_14_days"],
                rest_days,
            )
            results.append(load)

        return sorted(
            results,
            key=lambda row: (
                cls._risk_order(row["rotation_risk"]),
                row["minutes_last_7_days"],
                row["minutes_last_14_days"],
            ),
            reverse=True,
        )

    @staticmethod
    def _team_risk(rest_days, matches_7, matches_14):
        if (
            (rest_days is not None and rest_days <= 3)
            or matches_7 >= 3
        ):
            return "high"
        if (
            (rest_days is not None and rest_days <= 5)
            or matches_7 >= 2
            or matches_14 >= 4
        ):
            return "medium"
        return "low"

    @staticmethod
    def _player_risk(minutes_7, minutes_14, rest_days):
        if (
            minutes_7 >= 180
            and rest_days is not None
            and rest_days <= 4
        ):
            return "high"
        if (
            minutes_7 >= 120
            or minutes_14 >= 270
            or (
                minutes_7 >= 90
                and rest_days is not None
                and rest_days <= 4
            )
        ):
            return "medium"
        return "low"

    @staticmethod
    def _risk_order(value):
        return {
            "low": 0,
            "medium": 1,
            "high": 2,
        }[value]

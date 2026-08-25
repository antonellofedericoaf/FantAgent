from collections import defaultdict
from datetime import timedelta

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    Match,
    Player,
    Team,
)
from app.normalization.availability import (
    STATUS_INJURED,
    STATUS_NOT_CALLED,
    STATUS_SUSPENDED,
    availability_status,
)
from app.services.schedule_load_service import (
    ScheduleLoadService,
)


class RotationValidationService:

    def validate(
        self,
        team_name,
        season=None,
        minimum_samples=10,
    ):
        records = self._records(team_name, season)
        levels = self.summarize(records)
        conclusion = self._conclusion(
            levels,
            minimum_samples,
        )
        return {
            "team": team_name,
            "season": season,
            "observations": len(records),
            "levels": levels,
            "conclusion": conclusion,
            "minimum_samples": minimum_samples,
            "details": records,
        }

    def _records(self, team_name, season):
        db = SessionLocal()
        try:
            team = (
                db.query(Team)
                .filter(Team.name.ilike(team_name))
                .first()
            )
            if team is None:
                raise ValueError(
                    f"Squadra non trovata: {team_name}"
                )

            matches = (
                db.query(Match)
                .filter(
                    Match.status == "completed",
                    Match.competition_scope == "club",
                    Match.competition_type == "official",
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
            if season:
                matches = [
                    match
                    for match in matches
                    if match.football_season == season
                ]
            dated_matches = sorted(
                [
                    (
                    ScheduleLoadService._match_date(match),
                    match,
                    )
                    for match in matches
                    if ScheduleLoadService._match_date(match)
                ],
                key=lambda item: (item[0], item[1].id),
            )
            match_ids = [
                match.id
                for _, match in dated_matches
            ]
            rows = (
                db.query(Player, Match, Appearance)
                .join(
                    Appearance,
                    Appearance.player_id == Player.id,
                )
                .join(Match, Match.id == Appearance.match_id)
                .filter(
                    Player.team_id == team.id,
                    Match.id.in_(match_ids),
                )
                .all()
                if match_ids
                else []
            )
        finally:
            db.close()

        by_player = defaultdict(list)
        for player, match, appearance in rows:
            match_date = ScheduleLoadService._match_date(
                match
            )
            if match_date:
                by_player[player.id].append(
                    (match_date, match, appearance, player)
                )
        for values in by_player.values():
            values.sort(key=lambda item: item[0])

        match_dates = [
            match_date
            for match_date, _ in dated_matches
        ]
        records = []
        unavailable = {
            STATUS_INJURED,
            STATUS_SUSPENDED,
            STATUS_NOT_CALLED,
        }
        for player_rows in by_player.values():
            for index in range(1, len(player_rows)):
                (
                    target_date,
                    target_match,
                    target,
                    player,
                ) = player_rows[index]
                previous_date, _, previous, _ = (
                    player_rows[index - 1]
                )
                if previous.starter is not True:
                    continue
                status = availability_status({
                    "played": target.played,
                    "absence_status": target.absence_status,
                    "on_bench": target.on_bench,
                })
                if status in unavailable:
                    continue

                earlier_team_dates = [
                    value
                    for value in match_dates
                    if value < target_date
                ]
                if not earlier_team_dates:
                    continue
                last_team_date = max(earlier_team_dates)
                rest_days = (
                    target_date - last_team_date
                ).days
                matches_7 = sum(
                    value
                    >= target_date - timedelta(days=7)
                    for value in earlier_team_dates
                )
                matches_14 = sum(
                    value
                    >= target_date - timedelta(days=14)
                    for value in earlier_team_dates
                )
                prior = [
                    row
                    for row in player_rows[:index]
                    if row[0]
                    >= target_date - timedelta(days=14)
                ]
                minutes_7 = sum(
                    row[2].minutes or 0
                    for row in prior
                    if row[0]
                    >= target_date - timedelta(days=7)
                )
                minutes_14 = sum(
                    row[2].minutes or 0
                    for row in prior
                )
                player_risk = (
                    ScheduleLoadService._player_risk(
                        minutes_7,
                        minutes_14,
                        rest_days,
                    )
                )
                team_risk = (
                    ScheduleLoadService._team_risk(
                        rest_days,
                        matches_7,
                        matches_14,
                    )
                )
                records.append({
                    "player": player.name,
                    "date": target_date.isoformat(),
                    "match": (
                        f"{target_match.home_team} - "
                        f"{target_match.away_team}"
                    ),
                    "previous_date": (
                        previous_date.isoformat()
                    ),
                    "rest_days": rest_days,
                    "minutes_7": minutes_7,
                    "minutes_14": minutes_14,
                    "team_risk": team_risk,
                    "player_risk": player_risk,
                    "rotated": target.starter is not True,
                })
        return records

    @staticmethod
    def summarize(records):
        results = {}
        for level in ("low", "medium", "high"):
            selected = [
                row
                for row in records
                if row["player_risk"] == level
            ]
            rotated = sum(
                row["rotated"]
                for row in selected
            )
            results[level] = {
                "observations": len(selected),
                "rotations": rotated,
                "rotation_rate": (
                    round(
                        rotated / len(selected) * 100,
                        1,
                    )
                    if selected
                    else None
                ),
            }
        return results

    @staticmethod
    def _conclusion(levels, minimum_samples):
        low = levels["low"]
        elevated = [
            levels[level]
            for level in ("medium", "high")
            if (
                levels[level]["observations"]
                >= minimum_samples
            )
        ]
        if (
            low["observations"] < minimum_samples
            or not elevated
        ):
            return "insufficient_data"
        elevated_observations = sum(
            row["observations"]
            for row in elevated
        )
        elevated_rotations = sum(
            row["rotations"]
            for row in elevated
        )
        elevated_rate = (
            elevated_rotations
            / elevated_observations
            * 100
        )
        delta = elevated_rate - low["rotation_rate"]
        if delta >= 10:
            return "risk_supported"
        if delta <= -10:
            return "inverse_effect"
        return "no_clear_effect"

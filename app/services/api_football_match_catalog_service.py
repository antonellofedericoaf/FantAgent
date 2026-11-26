from datetime import date, datetime

from sqlalchemy import or_

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    AppearanceAdvancedStat,
    Match,
    MatchExternalIdentity,
    MatchTeamLineup,
)


class ApiFootballMatchCatalogService:

    TEAM_ALIASES = {
        "milan": ("Milan", "AC Milan"),
        "inter": (
            "Inter",
            "Inter Milan",
            "Internazionale",
            "FC Internazionale Milano",
        ),
        "roma": ("Roma", "AS Roma"),
        "lazio": ("Lazio", "SS Lazio"),
        "napoli": ("Napoli", "SSC Napoli"),
        "lecce": ("Lecce", "US Lecce"),
    }

    SORT_FIELDS = {
        "date",
        "match_id",
        "competition",
        "players",
        "players_with_stats",
        "lineups",
    }

    def list(
        self,
        team_name=None,
        season=None,
        from_date=None,
        to_date=None,
        friendlies_only=False,
        with_stats_only=False,
        sort_by="date",
        order="desc",
        limit=100,
    ):
        self._validate_sort(sort_by, order)
        start = self._parse_date(from_date)
        end = self._parse_date(to_date)
        db = SessionLocal()
        try:
            query = (
                db.query(Match, MatchExternalIdentity)
                .join(
                    MatchExternalIdentity,
                    MatchExternalIdentity.match_id == Match.id,
                )
                .filter(
                    MatchExternalIdentity.source == "api_football"
                )
            )
            if team_name:
                names = self.TEAM_ALIASES.get(
                    team_name.casefold().strip(),
                    (team_name,),
                )
                query = query.filter(or_(
                    *[
                        column.ilike(name)
                        for name in names
                        for column in (
                            Match.home_team,
                            Match.away_team,
                        )
                    ]
                ))
            if season:
                query = query.filter(
                    Match.football_season == season
                )
            if friendlies_only:
                query = query.filter(Match.is_friendly.is_(True))

            rows = []
            for match, identity in query.all():
                kickoff_date = self._match_date(match)
                if start and (
                    kickoff_date is None
                    or kickoff_date < start
                ):
                    continue
                if end and (
                    kickoff_date is None
                    or kickoff_date > end
                ):
                    continue
                lineup_count = (
                    db.query(MatchTeamLineup)
                    .filter(
                        MatchTeamLineup.match_id == match.id,
                        MatchTeamLineup.source == "api_football",
                    )
                    .count()
                )
                appearance_count = (
                    db.query(Appearance)
                    .filter(
                        Appearance.match_id == match.id,
                        Appearance.source == "api_football",
                    )
                    .count()
                )
                advanced = (
                    db.query(AppearanceAdvancedStat)
                    .join(
                        Appearance,
                        Appearance.id
                        == AppearanceAdvancedStat.appearance_id,
                    )
                    .filter(
                        Appearance.match_id == match.id,
                        AppearanceAdvancedStat.source
                        == "api_football",
                    )
                    .all()
                )
                stats_count = sum(
                    bool(item.raw_stats) for item in advanced
                )
                if with_stats_only and not stats_count:
                    continue
                rows.append({
                    "match_id": match.id,
                    "api_football_event_id": identity.external_id,
                    "date": match.date,
                    "kickoff_at": match.kickoff_at,
                    "competition": match.competition,
                    "match": (
                        f"{match.home_team} - {match.away_team}"
                    ),
                    "score": self._score(match),
                    "season": match.football_season,
                    "friendly": bool(match.is_friendly),
                    "lineups": lineup_count,
                    "players": appearance_count,
                    "players_with_stats": stats_count,
                    "source_url": identity.source_url,
                })
            return self._sort(
                rows,
                sort_by=sort_by,
                order=order,
            )[:limit]
        finally:
            db.close()

    @classmethod
    def _validate_sort(cls, sort_by, order):
        if sort_by not in cls.SORT_FIELDS:
            raise ValueError(
                "Ordinamento partite non valido. Valori: "
                + ", ".join(sorted(cls.SORT_FIELDS))
            )
        if order not in {"asc", "desc"}:
            raise ValueError("--order deve essere asc o desc.")

    @staticmethod
    def _sort(rows, sort_by, order):
        def value(row):
            current = (
                row.get("kickoff_at")
                if sort_by == "date"
                else row.get(sort_by)
            )
            if isinstance(current, str):
                return current.casefold()
            return current

        if order == "desc":
            return sorted(
                rows,
                key=lambda row: (
                    value(row) is not None,
                    value(row),
                ),
                reverse=True,
            )
        return sorted(
            rows,
            key=lambda row: (
                value(row) is None,
                value(row),
            ),
        )

    @staticmethod
    def _parse_date(value):
        if not value:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError as error:
            raise ValueError(
                "Le date devono usare il formato YYYY-MM-DD."
            ) from error

    @staticmethod
    def _match_date(match):
        if match.kickoff_at:
            try:
                return datetime.fromisoformat(
                    match.kickoff_at
                ).date()
            except ValueError:
                pass
        if match.date:
            try:
                return datetime.strptime(
                    match.date,
                    "%d.%m.%y",
                ).date()
            except ValueError:
                return None
        return None

    @staticmethod
    def _score(match):
        if (
            match.home_score is None
            or match.away_score is None
        ):
            return "-"
        return f"{match.home_score}-{match.away_score}"

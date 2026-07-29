from sqlalchemy.orm import Session

from app.database.models import (
    Appearance,
    Match,
    Player,
    PlayerExternalIdentity,
    PlayerInjury,
    PlayerStat,
    PredictionRun,
    StarterPrediction,
    Team,
)
from app.models.player_data import (
    FixtureData,
    PlayerData,
    PlayerMatchData,
)


class TeamRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_by_name(self, name: str):

        return (
            self.db.query(Team)
            .filter(Team.name == name)
            .first()
        )

    def get_or_create(self, name: str):

        team = self.get_by_name(name)

        if team:
            return team

        team = Team(name=name)

        self.db.add(team)
        self.db.commit()
        self.db.refresh(team)

        return team


class PlayerRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_by_external_id(
        self,
        source: str,
        external_id: str
    ):

        player = (
            self.db.query(Player)
            .join(
                PlayerExternalIdentity,
                PlayerExternalIdentity.player_id
                == Player.id,
            )
            .filter(
                PlayerExternalIdentity.source == source,
                PlayerExternalIdentity.external_id
                == external_id,
            )
            .first()
        )

        if player:
            return player

        return (
            self.db.query(Player)
            .filter(
                Player.external_source == source,
                Player.external_id == external_id,
            )
            .first()
        )

    def save(
        self,
        player: PlayerData,
        team_id: int
    ):

        db_player = self.get_by_external_id(
            player.external_source,
            player.external_id
        )

        if db_player:

            db_player.name = player.name
            db_player.team_id = team_id
            db_player.position = player.position
            db_player.role = player.role
            self._save_identity(db_player, player)

            return False

        db_player = Player(
            name=player.name,
            team_id=team_id,
            external_source=player.external_source,
            external_id=player.external_id,
            position=player.position,
            role=player.role,
        )

        self.db.add(db_player)
        self.db.flush()
        self._save_identity(db_player, player)

        return True

    def _save_identity(self, db_player, player):
        if (
            not player.external_source
            or not player.external_id
        ):
            return

        identity = (
            self.db.query(PlayerExternalIdentity)
            .filter(
                PlayerExternalIdentity.source
                == player.external_source,
                PlayerExternalIdentity.external_id
                == player.external_id,
            )
            .first()
        )

        if identity is None:
            identity = PlayerExternalIdentity(
                player_id=db_player.id,
                source=player.external_source,
                external_id=player.external_id,
            )
            self.db.add(identity)

        identity.player_id = db_player.id
        identity.profile_url = player.profile_url

        from datetime import datetime

        identity.last_seen_at = datetime.utcnow()

    def commit(self):
        self.db.commit()

    def sync_roster(
        self,
        team_id: int,
        source: str,
        active_external_ids: set[str],
    ):
        players = (
            self.db.query(Player)
            .filter(
                Player.team_id == team_id,
                Player.external_source == source,
            )
            .all()
        )

        activated = 0
        deactivated = 0

        for player in players:
            new_status = (
                "ACTIVE"
                if player.external_id
                in active_external_ids
                else "INACTIVE"
            )

            if player.status == new_status:
                continue

            player.status = new_status

            if new_status == "ACTIVE":
                activated += 1
            else:
                deactivated += 1

        return activated, deactivated


class PlayerMatchRepository:

    def __init__(self, db: Session):
        self.db = db

    def save_all(
        self,
        player_id: int,
        matches: list[PlayerMatchData],
    ):
        inserted = 0
        updated = 0

        for match_data in matches:
            match, match_created = self._save_match(
                match_data
            )
            appearance, appearance_created = (
                self._save_appearance(
                    player_id,
                    match,
                    match_data,
                )
            )
            self._save_stats(
                appearance,
                match_data,
            )

            if match_created or appearance_created:
                inserted += 1
            else:
                updated += 1

        return inserted, updated

    def _save_match(self, data: PlayerMatchData):
        match = (
            self.db.query(Match)
            .filter(
                Match.external_source == data.source,
                Match.external_id == data.external_match_id,
            )
            .first()
        )
        created = match is None

        if created:
            match = Match(
                external_source=data.source,
                external_id=data.external_match_id,
            )
            self.db.add(match)

        match.date = data.date
        match.status = "completed"
        match.competition = data.competition
        match.source_season = data.source_season
        match.football_season = data.football_season
        match.competition_type = data.competition_type
        match.competition_scope = data.competition_scope
        match.home_team = data.home_team
        match.away_team = data.away_team
        match.home_score = data.home_score
        match.away_score = data.away_score
        match.is_friendly = data.is_friendly
        match.match_url = data.match_url

        self.db.flush()
        return match, created

    def _save_appearance(
        self,
        player_id: int,
        match: Match,
        data: PlayerMatchData,
    ):
        appearance = (
            self.db.query(Appearance)
            .filter(
                Appearance.match_id == match.id,
                Appearance.player_id == player_id,
                Appearance.source == data.source,
            )
            .first()
        )
        created = appearance is None

        if created:
            appearance = Appearance(
                match_id=match.id,
                player_id=player_id,
                source=data.source,
            )
            self.db.add(appearance)

        appearance.starter = data.starter
        appearance.played = data.played
        appearance.minutes = data.minutes
        # Copie mantenute per il motore di analisi esistente.
        appearance.goals = data.goals
        appearance.assists = data.assists
        appearance.rating = data.rating
        appearance.on_bench = data.on_bench
        appearance.absence_status = data.absence_status
        appearance.substituted_in_minute = (
            data.substituted_in_minute
        )
        appearance.substituted_out_minute = (
            data.substituted_out_minute
        )

        self.db.flush()
        return appearance, created

    def _save_stats(
        self,
        appearance: Appearance,
        data: PlayerMatchData,
    ):
        stats = (
            self.db.query(PlayerStat)
            .filter(
                PlayerStat.appearance_id == appearance.id
            )
            .first()
        )

        if stats is None:
            stats = PlayerStat(
                appearance_id=appearance.id
            )
            self.db.add(stats)

        stats.goals = data.goals
        stats.assists = data.assists
        stats.yellow_cards = data.yellow_cards
        stats.red_cards = data.red_cards
        stats.saves = data.saves
        stats.shots_faced = data.shots_faced
        stats.raw_stats = data.raw_stats


class FixtureRepository:

    def __init__(self, db: Session):
        self.db = db

    def save_all(self, fixtures: list[FixtureData]):
        inserted = 0
        updated = 0

        for data in fixtures:
            match = (
                self.db.query(Match)
                .filter(
                    Match.external_source == data.source,
                    Match.external_id
                    == data.external_match_id,
                )
                .first()
            )
            if match is None:
                match = Match(
                    external_source=data.source,
                    external_id=data.external_match_id,
                )
                self.db.add(match)
                inserted += 1
            else:
                updated += 1

            match.date = data.date
            match.kickoff_at = data.kickoff_at
            match.status = "scheduled"
            match.competition = data.competition
            match.source_season = data.football_season
            match.football_season = data.football_season
            match.competition_type = data.competition_type
            match.competition_scope = data.competition_scope
            match.home_team = data.home_team
            match.away_team = data.away_team
            match.home_score = None
            match.away_score = None
            match.is_friendly = data.is_friendly
            match.match_url = data.match_url

        return inserted, updated


class PlayerInjuryRepository:

    def __init__(self, db: Session):
        self.db = db

    def save_all(self, player_id, injuries):
        inserted = 0
        updated = 0

        for data in injuries:
            injury = (
                self.db.query(PlayerInjury)
                .filter(
                    PlayerInjury.player_id == player_id,
                    PlayerInjury.source == data.source,
                    PlayerInjury.start_date
                    == data.start_date,
                    PlayerInjury.end_date
                    == data.end_date,
                    PlayerInjury.injury_type
                    == data.injury_type,
                )
                .first()
            )

            if injury is None:
                self.db.add(PlayerInjury(
                    player_id=player_id,
                    source=data.source,
                    start_date=data.start_date,
                    end_date=data.end_date,
                    injury_type=data.injury_type,
                ))
                inserted += 1
            else:
                updated += 1

        return inserted, updated

    def mark_checked(self, player_id):
        player = (
            self.db.query(Player)
            .filter(Player.id == player_id)
            .first()
        )
        if player:
            from datetime import datetime

            player.injuries_checked_at = datetime.utcnow()

    def find(self, team_name, player_name=None):
        query = (
            self.db.query(Team, Player, PlayerInjury)
            .join(Player, Player.team_id == Team.id)
            .join(
                PlayerInjury,
                PlayerInjury.player_id == Player.id,
            )
            .filter(Team.name.ilike(team_name))
        )

        if player_name:
            query = query.filter(
                Player.name.ilike(f"%{player_name}%")
            )

        return (
            query.order_by(
                PlayerInjury.start_date.desc()
            )
            .all()
        )

    def current_statuses(self, team_name, on_date=None):
        from datetime import date

        reference_date = (
            on_date or date.today()
        )
        if not isinstance(reference_date, str):
            reference_date = reference_date.isoformat()
        players = (
            self.db.query(Player)
            .join(Team, Player.team_id == Team.id)
            .filter(
                Team.name.ilike(team_name),
                Player.injuries_checked_at.is_not(None),
            )
            .all()
        )
        player_ids = [player.id for player in players]
        active_ids = set()

        if player_ids:
            active_ids = {
                row[0]
                for row in (
                    self.db.query(PlayerInjury.player_id)
                    .filter(
                        PlayerInjury.player_id.in_(player_ids),
                        PlayerInjury.start_date
                        <= reference_date,
                        (
                            PlayerInjury.end_date.is_(None)
                            | (
                                PlayerInjury.end_date
                                >= reference_date
                            )
                        ),
                    )
                    .all()
                )
            }

        return {
            player.name: {
                "status": (
                    "injured"
                    if player.id in active_ids
                    else "active"
                ),
                "checked_at": player.injuries_checked_at,
                "reference_date": reference_date,
            }
            for player in players
        }


class StarterPredictionRepository:

    def __init__(self, db: Session):
        self.db = db

    def save_all(
        self,
        predictions,
        team_name,
        season=None,
        competition_scope="club",
        model_version="starter_probability_v1",
        target_external_match_id=None,
    ):
        team = (
            self.db.query(Team)
            .filter(Team.name.ilike(team_name))
            .first()
        )
        target_match = None
        if target_external_match_id:
            target_match = (
                self.db.query(Match)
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

        run = PredictionRun(
            team_id=team.id,
            season=season,
            competition_scope=competition_scope,
            model_version=model_version,
            target_match_id=(
                target_match.id
                if target_match
                else None
            ),
        )
        self.db.add(run)
        self.db.flush()

        for row in predictions:
            self.db.add(StarterPrediction(
                prediction_run_id=run.id,
                player_id=row["player_id"],
                season=season,
                competition_scope=competition_scope,
                model_version=model_version,
                probability=row["starter_probability"],
                base_probability=row["base_probability"],
                confidence=row["confidence"],
                sample_size=row["sample_size"],
                availability_status=row["current_status"],
            ))

        self.db.commit()
        return {
            "run_id": run.id,
            "predictions_saved": len(predictions),
        }

    def find(
        self,
        team_name,
        player_name=None,
        season=None,
        limit=100,
    ):
        query = (
            self.db.query(
                Player,
                StarterPrediction,
            )
            .join(
                Player,
                Player.id
                == StarterPrediction.player_id,
            )
            .join(Team, Team.id == Player.team_id)
            .filter(Team.name.ilike(team_name))
        )

        if player_name:
            query = query.filter(
                Player.name.ilike(f"%{player_name}%")
            )
        if season:
            query = query.filter(
                StarterPrediction.season == season
            )

        return (
            query.order_by(
                StarterPrediction.generated_at.desc(),
                StarterPrediction.probability.desc(),
            )
            .limit(limit)
            .all()
        )


class AppearanceRepository:

    def __init__(self, db: Session):
        self.db = db

    def find(
        self,
        team_name: str,
        player_name=None,
        season=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
    ):
        query = (
            self.db.query(
                Team,
                Player,
                Match,
                Appearance,
                PlayerStat,
            )
            .join(Player, Player.team_id == Team.id)
            .join(
                Appearance,
                Appearance.player_id == Player.id,
            )
            .join(Match, Match.id == Appearance.match_id)
            .outerjoin(
                PlayerStat,
                PlayerStat.appearance_id == Appearance.id,
            )
            .filter(
                Team.name.ilike(team_name)
            )
        )

        if player_name:
            query = query.filter(
                Player.name.ilike(
                    f"%{player_name}%"
                )
            )

        if season:
            query = query.filter(
                Match.football_season == season
            )

        if friendlies_only:
            query = query.filter(
                Match.is_friendly.is_(True)
            )

        if official_only:
            query = query.filter(
                Match.is_friendly.is_(False)
            )

        if competition_scope != "all":
            query = query.filter(
                Match.competition_scope
                == competition_scope
            )

        return query.all()

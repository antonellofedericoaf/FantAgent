from sqlalchemy import or_, null
from sqlalchemy.orm import Session
from datetime import date, datetime

from app.database.models import (
    Appearance,
    Match,
    Player,
    PlayerAvailabilityEvent,
    PlayerExternalIdentity,
    PlayerInjury,
    PlayerTeamMembership,
    PlayerTacticalProfile,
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
            self._sync_team_membership(
                db_player,
                team_id,
                player.external_source,
            )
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
        self._sync_team_membership(
            db_player,
            team_id,
            player.external_source,
        )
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

        identity.last_seen_at = datetime.utcnow()

    def _sync_team_membership(
        self,
        player,
        team_id,
        source,
    ):
        if not source:
            return

        today = date.today()
        active_memberships = (
            self.db.query(PlayerTeamMembership)
            .filter(
                PlayerTeamMembership.player_id == player.id,
                PlayerTeamMembership.source == source,
                PlayerTeamMembership.is_active.is_(True),
            )
            .all()
        )
        current = None
        closed_membership = False

        for membership in active_memberships:
            if membership.team_id == team_id:
                current = membership
                continue

            membership.is_active = False
            membership.last_seen_on = today
            closed_membership = True

        if current:
            current.last_seen_on = None
            return

        if closed_membership:
            self.db.flush()

        self.db.add(PlayerTeamMembership(
            player_id=player.id,
            team_id=team_id,
            source=source,
            first_seen_on=today,
            is_active=True,
        ))

    def commit(self):
        self.db.commit()

    def save_external_identity(
        self,
        player_id,
        source,
        external_id,
        profile_url=None,
    ):
        identity = (
            self.db.query(PlayerExternalIdentity)
            .filter(
                PlayerExternalIdentity.source == source,
                PlayerExternalIdentity.external_id
                == external_id,
            )
            .first()
        )
        if identity and identity.player_id != player_id:
            raise ValueError(
                "Identità esterna già associata a un altro "
                f"giocatore: {source}/{external_id}"
            )
        if identity is None:
            identity = PlayerExternalIdentity(
                player_id=player_id,
                source=source,
                external_id=external_id,
            )
            self.db.add(identity)

        identity.profile_url = profile_url
        identity.last_seen_at = datetime.utcnow()
        return identity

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
                self._close_team_memberships(
                    player.id,
                    source,
                )
                deactivated += 1

        return activated, deactivated

    def _close_team_memberships(
        self,
        player_id,
        source,
    ):
        memberships = (
            self.db.query(PlayerTeamMembership)
            .filter(
                PlayerTeamMembership.player_id == player_id,
                PlayerTeamMembership.source == source,
                PlayerTeamMembership.is_active.is_(True),
            )
            .all()
        )

        for membership in memberships:
            membership.is_active = False
            membership.last_seen_on = date.today()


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
        self.unchanged = 0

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
            stats_changed = self._save_stats(
                appearance,
                match_data,
            )

            if match_created or appearance_created:
                inserted += 1
            elif self._last_match_changed or self._last_appearance_changed or stats_changed:
                updated += 1
            else:
                self.unchanged += 1

        return inserted, updated

    def latest_date(
        self,
        player_id,
        season=None,
        competition_scope="club",
        source=None,
    ):
        from app.normalization.season import (
            parse_diretta_date,
        )

        query = (
            self.db.query(Match.date)
            .join(
                Appearance,
                Appearance.match_id == Match.id,
            )
            .filter(
                Appearance.player_id == player_id,
                Match.status == "completed",
            )
        )
        if source:
            query = query.filter(Appearance.source == source)
        if season:
            query = query.filter(
                Match.football_season == season
            )

        if competition_scope != "all":
            query = query.filter(
                Match.competition_scope
                == competition_scope
            )


        parsed = [
            value
            for (raw_date,) in query.all()
            if (
                value := parse_diretta_date(
                    raw_date
                )
            )
        ]
        return max(parsed) if parsed else None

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

        self._last_match_changed = created or self.db.is_modified(match, include_collections=False)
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

        if created:
            # Unknown source values must remain NULL instead of becoming the
            # ORM's zero/False defaults on first insert and changing on replay.
            for field in ("played","starter","minutes","goals","assists","on_bench"):
                if getattr(data,field) is None:
                    setattr(appearance,field,null())
        self._last_appearance_changed = created or self.db.is_modified(appearance, include_collections=False)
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
        return stats in self.db.new or self.db.is_modified(stats, include_collections=False)


class FixtureRepository:

    def __init__(self, db: Session):
        self.db = db

    def save_all(self, fixtures: list[FixtureData]):
        inserted = 0
        updated = 0

        self.unchanged = 0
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
            created = match is None
            if created:
                match = Match(
                    external_source=data.source,
                    external_id=data.external_match_id,
                )
                self.db.add(match)
                inserted += 1

            match.date = data.date
            match.kickoff_at = data.kickoff_at
            match.status = data.status
            match.competition = data.competition
            match.source_season = data.football_season
            match.football_season = data.football_season
            match.competition_type = data.competition_type
            match.competition_scope = data.competition_scope
            match.home_team = data.home_team
            match.away_team = data.away_team
            match.home_score = data.home_score
            match.away_score = data.away_score
            match.is_friendly = data.is_friendly
            match.match_url = data.match_url
            if not created:
                if self.db.is_modified(match, include_collections=False):
                    updated += 1
                else:
                    self.unchanged += 1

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


class PlayerAvailabilityRepository:

    def __init__(self, db: Session):
        self.db = db

    def save(
        self,
        player_id,
        status,
        start_date,
        end_date=None,
        reason=None,
        source="manual",
    ):
        event = (
            self.db.query(PlayerAvailabilityEvent)
            .filter(
                PlayerAvailabilityEvent.player_id
                == player_id,
                PlayerAvailabilityEvent.source == source,
                PlayerAvailabilityEvent.status == status,
                PlayerAvailabilityEvent.start_date
                == start_date,
                PlayerAvailabilityEvent.end_date
                == end_date,
            )
            .first()
        )
        inserted = event is None
        if event is None:
            event = PlayerAvailabilityEvent(
                player_id=player_id,
                source=source,
                status=status,
                start_date=start_date,
                end_date=end_date,
            )
            self.db.add(event)

        event.reason = reason
        self.db.commit()
        self.db.refresh(event)
        return event, inserted

    def find(
        self,
        team_name,
        player_name=None,
        active_on=None,
    ):
        query = (
            self.db.query(
                Team,
                Player,
                PlayerAvailabilityEvent,
            )
            .join(Player, Player.team_id == Team.id)
            .join(
                PlayerAvailabilityEvent,
                PlayerAvailabilityEvent.player_id
                == Player.id,
            )
            .filter(Team.name.ilike(team_name))
        )
        if player_name:
            query = query.filter(
                Player.name.ilike(f"%{player_name}%")
            )
        if active_on:
            query = query.filter(
                PlayerAvailabilityEvent.start_date
                <= active_on,
                (
                    PlayerAvailabilityEvent.end_date.is_(None)
                    | (
                        PlayerAvailabilityEvent.end_date
                        >= active_on
                    )
                ),
            )
        return query.order_by(
            PlayerAvailabilityEvent.start_date.desc(),
            Player.name,
        ).all()

    def current_statuses(self, team_name, on_date=None):
        from app.models.availability import select_status

        reference_date = on_date or date.today()
        if not isinstance(reference_date, str):
            reference_date = reference_date.isoformat()

        grouped = {}
        for _, player, event in self.find(
            team_name,
            active_on=reference_date,
        ):
            grouped.setdefault(player.name, []).append({
                "status": event.status,
                "reason": event.reason,
                "source": event.source,
                "start_date": event.start_date,
                "end_date": event.end_date,
            })

        return {
            player: {
                **select_status(events),
                "reference_date": reference_date,
            }
            for player, events in grouped.items()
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
                transfer_context=row.get(
                    "transfer_context"
                ),
                current_team_sample_size=row.get(
                    "current_team_sample_size"
                ),
                previous_team_sample_size=row.get(
                    "previous_team_sample_size"
                ),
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


class TacticalProfileRepository:

    def __init__(self, db: Session):
        self.db = db

    def save(
        self,
        player_id,
        data,
    ):
        profile = (
            self.db.query(PlayerTacticalProfile)
            .filter(
                PlayerTacticalProfile.player_id
                == player_id,
                PlayerTacticalProfile.source
                == data.source,
            )
            .first()
        )
        created = profile is None

        if created:
            profile = PlayerTacticalProfile(
                player_id=player_id,
                source=data.source,
            )
            self.db.add(profile)

        profile.primary_position = (
            data.primary_position
        )
        profile.positions = data.positions
        profile.raw_positions = data.raw_positions
        profile.profile_url = data.profile_url
        profile.collected_at = datetime.utcnow()
        return created

    def find_for_team(
        self,
        team_name,
        source="fotmob",
        active_only=True,
    ):
        query = (
            self.db.query(Player, PlayerTacticalProfile)
            .join(
                PlayerTacticalProfile,
                PlayerTacticalProfile.player_id
                == Player.id,
            )
            .join(Team, Team.id == Player.team_id)
            .filter(
                Team.name.ilike(team_name),
            )
        )
        if source:
            query = query.filter(
                PlayerTacticalProfile.source == source
            )
        if active_only:
            query = query.filter(
                Player.status == "ACTIVE"
            )
        return query.order_by(
            PlayerTacticalProfile.source.asc()
        ).all()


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
        competition=None,
        active_only=False,
        historical_roster=False,
        all_teams=False,
        fixture_team_name=None,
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
            # Retired provider: keep stored data, exclude it from live reads.
            .filter(Appearance.source != "sofascore")
        )

        if not historical_roster and not all_teams:
            query = query.filter(Team.name.ilike(team_name))
        if player_name:
            query = query.filter(
                Player.name.ilike(
                    f"%{player_name}%"
                )
            )

        if active_only and not historical_roster and not all_teams:
            query = query.filter(
                Player.status == "ACTIVE"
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

        if fixture_team_name:
            query = query.filter(or_(
                Match.home_team.ilike(f"%{fixture_team_name}%"),
                Match.away_team.ilike(f"%{fixture_team_name}%"),
            ))
        if competition:
            query = query.filter(Match.competition.ilike(f"%{competition}%"))

        records = query.all()
        if not historical_roster:
            return records

        grouped = {}
        for record in records:
            grouped.setdefault(record[1].id, []).append(record)
        selected = []
        for player_records in grouped.values():
            player_records.sort(
                key=lambda record: datetime.strptime(record[2].date, "%d.%m.%y"),
                reverse=True,
            )
            counts = {}
            names = {}
            for record in player_records[:5]:
                match = record[2]
                for value in (match.home_team, match.away_team):
                    if value:
                        key = value.casefold()
                        counts[key] = counts.get(key, 0) + 1
                        names[key] = value
            if not counts:
                continue
            inferred = names[max(counts, key=counts.get)]
            if inferred.casefold() == team_name.casefold():
                selected.extend(player_records)
        return selected

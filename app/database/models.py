from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    Float,
    ForeignKey,
    JSON,
    UniqueConstraint,
    Date,
)

from datetime import datetime

from .connection import Base


class Team(Base):

    __tablename__ = "teams"

    id = Column(Integer, primary_key=True)

    name = Column(
        String(100),
        unique=True,
        nullable=False
    )

    country = Column(String(50))

    league = Column(String(50))

    created_at = Column(
        DateTime,
        default=datetime.utcnow
    )


class Player(Base):

    __tablename__ = "players"
    __table_args__ = (
        UniqueConstraint(
            "external_source",
            "external_id",
            name="uq_players_source_external_id",
        ),
    )

    id = Column(
        Integer,
        primary_key=True
    )

    name = Column(
        String(100),
        nullable=False
    )

    position = Column(
        String(30)
    )

    team_id = Column(
        Integer,
        ForeignKey("teams.id")
    )

    role = Column(
    String(20)
    )


    depth_order = Column(
    Integer,
    default=1
    )


    status = Column(
    String(20),
    default="ACTIVE"
    )

    injuries_checked_at = Column(DateTime)

    external_source = Column(
    String(30)
    )

    external_id = Column(
    String(50)
    )


class PlayerExternalIdentity(Base):

    __tablename__ = "player_external_identities"
    __table_args__ = (
        UniqueConstraint(
            "source",
            "external_id",
            name="uq_player_external_identity",
        ),
        UniqueConstraint(
            "player_id",
            "source",
            name="uq_player_identity_source",
        ),
    )

    id = Column(Integer, primary_key=True)

    player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )

    source = Column(String(30), nullable=False)

    external_id = Column(String(100), nullable=False)

    profile_url = Column(String(500))

    last_seen_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class PlayerTeamMembership(Base):

    __tablename__ = "player_team_memberships"

    id = Column(Integer, primary_key=True)

    player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )

    team_id = Column(
        Integer,
        ForeignKey("teams.id"),
        nullable=False,
    )

    source = Column(String(30), nullable=False)

    first_seen_on = Column(
        Date,
        nullable=False,
    )

    last_seen_on = Column(Date)

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
    )

    transfer_type = Column(String(30))

    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class PlayerMerge(Base):

    __tablename__ = "player_merges"
    __table_args__ = (
        UniqueConstraint(
            "source_player_id",
            name="uq_player_merge_source",
        ),
    )

    id = Column(Integer, primary_key=True)

    source_player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )

    target_player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )

    reason = Column(String(100), nullable=False)

    details = Column(JSON)

    merged_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class PlayerTacticalProfile(Base):

    __tablename__ = "player_tactical_profiles"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "source",
            name="uq_player_tactical_profile",
        ),
    )

    id = Column(Integer, primary_key=True)

    player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )

    source = Column(String(30), nullable=False)

    primary_position = Column(String(40))

    positions = Column(JSON, nullable=False)

    raw_positions = Column(JSON)

    profile_url = Column(String(500))

    collected_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class Match(Base):

    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint(
            "external_source",
            "external_id",
            name="uq_matches_source_external_id",
        ),
    )

    id = Column(
        Integer,
        primary_key=True
    )

    date = Column(
        String(20)
    )

    kickoff_at = Column(String(40))

    status = Column(
        String(20),
        default="completed",
    )

    competition = Column(
        String(150)
    )

    external_source = Column(String(30))

    external_id = Column(String(50))

    source_season = Column(String(20))

    football_season = Column(String(20))

    competition_type = Column(String(30))

    competition_scope = Column(
        String(30),
        default="club",
    )

    home_team = Column(
        String(100)
    )

    away_team = Column(
        String(100)
    )

    home_score = Column(
        Integer
    )

    away_score = Column(
        Integer
    )

    is_friendly = Column(
        Boolean,
        default=False
    )

    match_url = Column(String(500))


class Appearance(Base):

    __tablename__ = "appearances"
    __table_args__ = (
        UniqueConstraint(
            "match_id",
            "player_id",
            "source",
            name="uq_appearances_match_player_source",
        ),
    )

    id = Column(
        Integer,
        primary_key=True
    )

    match_id = Column(
        Integer,
        ForeignKey("matches.id")
    )

    player_id = Column(
        Integer,
        ForeignKey("players.id")
    )

    source = Column(String(30), default="diretta")

    played = Column(Boolean, default=False)

    starter = Column(
        Boolean,
        default=False
    )

    minutes = Column(
        Integer,
        default=0
    )

    goals = Column(
        Integer,
        default=0
    )

    assists = Column(
        Integer,
        default=0
    )

    rating = Column(Float)

    on_bench = Column(Boolean, default=False)

    absence_status = Column(String(100))

    substituted_in_minute = Column(Integer)

    substituted_out_minute = Column(Integer)


class PlayerStat(Base):

    __tablename__ = "player_stats"
    __table_args__ = (
        UniqueConstraint(
            "appearance_id",
            name="uq_player_stats_appearance",
        ),
    )

    id = Column(Integer, primary_key=True)

    appearance_id = Column(
        Integer,
        ForeignKey("appearances.id"),
        nullable=False,
    )

    goals = Column(Integer)

    assists = Column(Integer)

    yellow_cards = Column(Integer)

    red_cards = Column(Integer)

    saves = Column(Integer)

    shots_faced = Column(Integer)

    raw_stats = Column(JSON)


class PlayerInjury(Base):

    __tablename__ = "player_injuries"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "source",
            "start_date",
            "end_date",
            "injury_type",
            name="uq_player_injuries_natural_key",
        ),
    )

    id = Column(Integer, primary_key=True)

    player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )

    source = Column(
        String(30),
        nullable=False,
        default="diretta",
    )

    start_date = Column(String(10), nullable=False)

    end_date = Column(String(10))

    injury_type = Column(String(200), nullable=False)

    collected_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class PlayerAvailabilityEvent(Base):

    __tablename__ = "player_availability_events"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "source",
            "status",
            "start_date",
            "end_date",
            name="uq_player_availability_event",
        ),
    )

    id = Column(Integer, primary_key=True)
    player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )
    source = Column(
        String(30),
        nullable=False,
        default="manual",
    )
    status = Column(String(30), nullable=False)
    reason = Column(String(250))
    start_date = Column(String(10), nullable=False)
    end_date = Column(String(10))
    collected_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class PlayerSuspension(Base):

    __tablename__ = "player_suspensions"
    __table_args__ = (
        UniqueConstraint(
            "player_id",
            "source_url",
            name="uq_player_suspension_source",
        ),
    )

    id = Column(Integer, primary_key=True)
    player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )
    source = Column(
        String(30),
        nullable=False,
        default="lega_serie_a",
    )
    source_url = Column(String(500), nullable=False)
    season = Column(String(20))
    source_matchday = Column(Integer)
    matches_total = Column(Integer, nullable=False)
    decision_date = Column(String(10), nullable=False)
    collected_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class Event(Base):

    __tablename__ = "events"

    id = Column(
        Integer,
        primary_key=True
    )

    match_id = Column(
        Integer,
        ForeignKey("matches.id")
    )

    player_id = Column(
        Integer,
        ForeignKey("players.id")
    )

    type = Column(
        String(50)
    )

    minute = Column(
        Integer
    )


class Source(Base):

    __tablename__ = "sources"

    id = Column(
        Integer,
        primary_key=True
    )

    name = Column(
        String(100),
        nullable=False
    )

    reliability = Column(
        Integer
    )


class PlayerScore(Base):

    __tablename__ = "player_scores"


    id = Column(
        Integer,
        primary_key=True
    )


    player_id = Column(
        Integer,
        ForeignKey("players.id")
    )


    calculated_at = Column(
        DateTime,
        default=datetime.utcnow
    )


    matches = Column(
        Integer
    )


    minutes = Column(
        Integer
    )


    starter_probability = Column(
        Float
    )


    fantasy_index = Column(
        Float
    )


    source = Column(
        String(50),
        default="FantAgent Engine"
    )


class PredictionRun(Base):

    __tablename__ = "prediction_runs"

    id = Column(Integer, primary_key=True)

    team_id = Column(
        Integer,
        ForeignKey("teams.id"),
        nullable=False,
    )

    season = Column(String(20))

    competition_scope = Column(
        String(30),
        nullable=False,
        default="club",
    )

    model_version = Column(
        String(50),
        nullable=False,
    )

    target_match_id = Column(
        Integer,
        ForeignKey("matches.id"),
    )

    generated_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class PredictionEvaluation(Base):

    __tablename__ = "prediction_evaluations"
    __table_args__ = (
        UniqueConstraint(
            "prediction_run_id",
            name="uq_prediction_evaluation_run",
        ),
    )

    id = Column(Integer, primary_key=True)
    prediction_run_id = Column(
        Integer,
        ForeignKey("prediction_runs.id"),
        nullable=False,
    )
    target_match_id = Column(
        Integer,
        ForeignKey("matches.id"),
        nullable=False,
    )
    predictions = Column(Integer, nullable=False)
    evaluated = Column(Integer, nullable=False)
    coverage = Column(Float, nullable=False)
    accuracy = Column(Float)
    brier_score = Column(Float)
    evaluated_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class StarterPrediction(Base):

    __tablename__ = "starter_predictions"

    id = Column(Integer, primary_key=True)

    prediction_run_id = Column(
        Integer,
        ForeignKey("prediction_runs.id"),
    )

    player_id = Column(
        Integer,
        ForeignKey("players.id"),
        nullable=False,
    )

    season = Column(String(20))

    competition_scope = Column(
        String(30),
        nullable=False,
        default="club",
    )

    model_version = Column(
        String(50),
        nullable=False,
    )

    probability = Column(Float, nullable=False)

    base_probability = Column(Float, nullable=False)

    confidence = Column(Float, nullable=False)

    sample_size = Column(Integer, nullable=False)

    availability_status = Column(String(30))

    transfer_context = Column(String(30))

    current_team_sample_size = Column(Integer)

    previous_team_sample_size = Column(Integer)

    generated_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class Lineup(Base):

    __tablename__ = "lineups"


    id = Column(
        Integer,
        primary_key=True
    )


    match_id = Column(
        Integer,
        ForeignKey("matches.id")
    )


    player_id = Column(
        Integer,
        ForeignKey("players.id")
    )


    position = Column(
        String(20)
    )


    starter = Column(
        Boolean,
        default=True
    )


    formation = Column(
        String(20)
    )


class MatchExternalIdentity(Base):

    __tablename__ = "match_external_identities"
    __table_args__ = (
        UniqueConstraint(
            "source",
            "external_id",
            name="uq_match_external_identity",
        ),
    )

    id = Column(Integer, primary_key=True)
    match_id = Column(
        Integer,
        ForeignKey("matches.id"),
        nullable=False,
    )
    source = Column(String(30), nullable=False)
    external_id = Column(String(100), nullable=False)
    source_url = Column(String(500))
    matched_by = Column(String(30), nullable=False)
    last_seen_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class MatchTeamLineup(Base):

    __tablename__ = "match_team_lineups"
    __table_args__ = (
        UniqueConstraint(
            "match_id",
            "team_name",
            "source",
            name="uq_match_team_lineup",
        ),
    )

    id = Column(Integer, primary_key=True)
    match_id = Column(
        Integer,
        ForeignKey("matches.id"),
        nullable=False,
    )
    team_name = Column(String(100), nullable=False)
    source = Column(String(30), nullable=False)
    formation = Column(String(20))
    confirmed = Column(Boolean, default=False)
    raw_data = Column(JSON)
    collected_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )


class AppearanceAdvancedStat(Base):

    __tablename__ = "appearance_advanced_stats"
    __table_args__ = (
        UniqueConstraint(
            "appearance_id",
            "source",
            name="uq_appearance_advanced_stat",
        ),
    )

    id = Column(Integer, primary_key=True)
    appearance_id = Column(
        Integer,
        ForeignKey("appearances.id"),
        nullable=False,
    )
    source = Column(String(30), nullable=False)
    passes_attempted = Column(Integer)
    passes_completed = Column(Integer)
    key_passes = Column(Integer)
    shots = Column(Integer)
    shots_on_target = Column(Integer)
    tackles = Column(Integer)
    interceptions = Column(Integer)
    duels_won = Column(Integer)
    rating = Column(Float)
    raw_stats = Column(JSON, nullable=False)
    collected_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    @property
    def passes_failed(self):
        if (
            self.passes_attempted is None
            or self.passes_completed is None
        ):
            return None
        return max(
            0,
            self.passes_attempted - self.passes_completed,
        )


class OtherMatchSource(Base):

    __tablename__ = "other_match_sources"
    __table_args__ = (
        UniqueConstraint(
            "match_id",
            "source_url",
            name="uq_other_match_source_url",
        ),
    )

    id = Column(Integer, primary_key=True)
    match_id = Column(
        Integer,
        ForeignKey("matches.id"),
        nullable=False,
    )
    source_name = Column(String(100), nullable=False)
    source_url = Column(String(1000), nullable=False)
    source_title = Column(String(300))
    evidence_text = Column(String)
    extracted_data = Column(JSON, nullable=False, default=dict)
    confidence = Column(Float)
    verification_status = Column(
        String(20),
        nullable=False,
        default="draft",
    )
    notes = Column(String)
    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )
    comparison_data = Column(JSON, nullable=False, default=dict)
    promoted_at = Column(DateTime)
    promotion_result = Column(JSON)


class EventoManualeGiocatore(Base):
    """Administrator observation; fixed impact comes from the vote configuration."""
    __tablename__ = 'vt90_manual_events'
    id = Column(Integer, primary_key=True)
    id_partita = Column(Integer, ForeignKey('matches.id'), nullable=False)
    id_giocatore = Column(Integer, ForeignKey('players.id'), nullable=False)
    codice_evento = Column(String(60), nullable=False)
    gravita = Column(String(15), nullable=False, default='GRAVE')
    note_opzionali = Column(String(2000))
    request_id = Column(String(36), nullable=False, unique=True)
    revision = Column(Integer, nullable=False, default=1)
    # SQL migration enforces these references to saas_users (outside this ORM).
    creato_da_id = Column(Integer)
    aggiornato_da_id = Column(Integer)
    origine = Column(String(15), nullable=False, default='admin')
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    deleted_at = Column(DateTime(timezone=True))

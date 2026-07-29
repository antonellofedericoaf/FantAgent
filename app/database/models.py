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
        String(50)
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

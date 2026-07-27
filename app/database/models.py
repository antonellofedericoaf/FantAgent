from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    Float,
    ForeignKey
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


class Match(Base):

    __tablename__ = "matches"

    id = Column(
        Integer,
        primary_key=True
    )

    date = Column(
        String(20)
    )

    competition = Column(
        String(50)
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


class Appearance(Base):

    __tablename__ = "appearances"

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
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.connection import Base
from app.database.models import (
    Appearance,
    Match,
    Player,
    PlayerStat,
    Team,
)
from app.database.repositories import PlayerMatchRepository
from app.models.player_data import PlayerMatchData


engine = create_engine("sqlite:///:memory:")
Base.metadata.create_all(engine)
session = sessionmaker(bind=engine)()

team = Team(name="Napoli")
session.add(team)
session.flush()

player = Player(
    name="Alex Meret",
    team_id=team.id,
    external_source="diretta",
    external_id="EBsz2tTd",
)
session.add(player)
session.flush()

match_data = PlayerMatchData(
    external_match_id="CvizueT8",
    date="26.07.26",
    competition="Amichevoli per Club (Mondo)",
    source_season="2026-2026",
    football_season="2026-2027",
    competition_type="friendly",
    is_friendly=True,
    home_team="Napoli",
    away_team="Carrarese",
    home_score=2,
    away_score=0,
    minutes=66,
    saves=2,
    shots_faced=2,
    raw_stats={"649": {"value": "2", "type": "saves"}},
)

repository = PlayerMatchRepository(session)

assert repository.save_all(player.id, [match_data]) == (1, 0)
session.commit()

match_data.minutes = 90
match_data.saves = 3

assert repository.save_all(player.id, [match_data]) == (0, 1)
session.commit()

assert session.query(Match).count() == 1
assert session.query(Appearance).count() == 1
assert session.query(PlayerStat).count() == 1

appearance = session.query(Appearance).one()
stats = session.query(PlayerStat).one()

assert appearance.minutes == 90
assert stats.saves == 3
assert stats.raw_stats["649"]["type"] == "saves"

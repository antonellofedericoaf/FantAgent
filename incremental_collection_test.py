from datetime import date, datetime, timedelta

from app.collectors.diretta.player_collector import (
    PlayerCollector,
)
from app.services.collect_service import CollectService
from app.models.player_data import PlayerMatchData
from app.services.league_collect_service import (
    LeagueCollectService,
)


def match(date):
    return PlayerMatchData(
        external_match_id=date,
        date=date,
        competition="Serie A",
        source_season="2026-2027",
        football_season="2026-2027",
        competition_type="official",
        competition_scope="club",
        is_friendly=False,
        home_team="A",
        away_team="B",
        home_score=0,
        away_score=0,
        source="diretta",
    )


recent_page = [
    match("29.07.26"),
    match("22.07.26"),
]
assert PlayerCollector._can_skip_pagination(
    recent_page,
    from_date="2026-07-22",
)
assert not PlayerCollector._can_skip_pagination(
    recent_page,
    from_date="2026-07-01",
)
assert PlayerCollector._reached_date_boundary(
    recent_page,
    from_date="2026-07-22",
)
assert CollectService._overlap_date(
    date(2026, 7, 31), 3
) == date(2026, 7, 28)
assert CollectService._latest_start(
    "2026-07-01", date(2026, 7, 28)
) == date(2026, 7, 28)
now = datetime(2026, 7, 31, 12, 0)
assert CollectService._is_recent(
    now - timedelta(hours=11), 12, now=now
)
assert not CollectService._is_recent(
    now - timedelta(hours=13), 12, now=now
)
assert CollectService._new_result_ids(
    ["old", "new"], {"old"}
) == {"new"}
assert not CollectService._new_result_ids(
    ["old"], {"old"}
)

checkpoint = LeagueCollectService._new_checkpoint(
    "Serie A",
    "2026-2027",
    full=True,
    incremental=True,
)
LeagueCollectService._validate_resume_config(
    checkpoint,
    full=True,
    previous_season=False,
    incremental=True,
)
try:
    LeagueCollectService._validate_resume_config(
        checkpoint,
        full=True,
        previous_season=False,
        incremental=False,
    )
except ValueError:
    pass
else:
    raise AssertionError(
        "Checkpoint incompatibile accettato"
    )

print("[OK] incremental collection")

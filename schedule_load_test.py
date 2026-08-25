from app.services.schedule_load_service import (
    ScheduleLoadService,
)


assert ScheduleLoadService._team_risk(
    rest_days=3,
    matches_7=2,
    matches_14=3,
) == "high"

assert ScheduleLoadService._team_risk(
    rest_days=5,
    matches_7=1,
    matches_14=2,
) == "medium"

assert ScheduleLoadService._team_risk(
    rest_days=9,
    matches_7=1,
    matches_14=2,
) == "low"

assert ScheduleLoadService._player_risk(
    minutes_7=180,
    minutes_14=270,
    rest_days=3,
) == "high"

assert ScheduleLoadService._player_risk(
    minutes_7=90,
    minutes_14=280,
    rest_days=7,
) == "medium"

assert ScheduleLoadService._player_risk(
    minutes_7=60,
    minutes_14=120,
    rest_days=7,
) == "low"

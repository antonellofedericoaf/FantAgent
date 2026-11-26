from datetime import datetime,timedelta,timezone
import pytest
from app.services.api_football_roster_service import ApiFootballRosterService as R


NOW=datetime(2026,11,17,12,tzinfo=timezone.utc)

def inputs():
    snapshots=[{"payload":{"team":{"id":1,"name":"Inter"},"players":[{"id":7}]},"request_key":"first","fetched_at":NOW},
               {"payload":{"team":{"id":2,"name":"AC Milan"},"players":[{"id":8}]},"request_key":"second","fetched_at":NOW}]
    teams=[{"id":10,"name":"Inter"},{"id":20,"name":"Milan"}]
    identities=[{"external_id":"7","id":70,"team_id":10,"status":"INACTIVE"},{"external_id":"8","id":80,"team_id":20,"status":"ACTIVE"}]
    return snapshots,teams,identities


def test_confirmed_current_identity_can_be_activated_with_audit_values():
    data=inputs();result=R.plan(*data,"2026-2027",now=NOW,expected_teams=2)
    assert len(result["changes"])==1
    row=result["changes"][0]
    assert row["player"]==70 and row["old_status"]=="INACTIVE" and row["new_status"]=="ACTIVE"
    assert row["old_team"]==row["new_team"]==10
    assert row["key"]=="first" and row["fetched"]==NOW


def test_previous_season_cannot_activate_historical_players():
    with pytest.raises(ValueError,match="corrente"):
        R.plan(*inputs(),"2025-2026",now=NOW,expected_teams=2)


def test_stale_or_partial_official_rosters_are_rejected():
    snapshots,teams,players=inputs();snapshots[0]["fetched_at"]=NOW-timedelta(days=2)
    with pytest.raises(ValueError,match="recenti"):
        R.plan(snapshots,teams,players,"2026-2027",now=NOW,expected_teams=2)
    with pytest.raises(ValueError,match="tutte"):
        R.plan(*inputs(),"2026-2027",now=NOW,expected_teams=20)


def test_ambiguous_club_or_unverified_player_never_changes_current_state():
    snapshots,teams,players=inputs();snapshots[1]["payload"]["players"]=[{"id":7},{"id":999}]
    result=R.plan(snapshots,teams,players,"2026-2027",now=NOW,expected_teams=2)
    assert result["changes"]==[]
    assert result["ambiguous_player_ids"]==[7] and result["unknown_player_ids"]==[999]


def test_protected_status_is_preserved():
    snapshots,teams,players=inputs();players[0]["status"]="MANUAL_EXCLUSION"
    result=R.plan(snapshots,teams,players,"2026-2027",now=NOW,expected_teams=2)
    assert result["changes"]==[] and result["protected_status_ids"]==[7]

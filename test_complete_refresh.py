"""All dashboard refresh sections run together, preserving budgets and failures."""
from datetime import datetime,timezone
from unittest.mock import MagicMock,patch
import pytest
from app.services.api_football_recent_service import ApiFootballRecentService
from app.services.api_football_bulk_service import ApiFootballBulkService,BulkSectionError


def recent():
    service=object.__new__(ApiFootballRecentService)
    service.days,service.event_limit,service.team_limit,service.include_cups=7,3,None,False
    service.store,service.importer=MagicMock(),MagicMock()
    service.players,service.standings,service.simple,service.emit=MagicMock(),MagicMock(),MagicMock(),MagicMock()
    service.fixture_details=MagicMock()
    service.stage=MagicMock(side_effect=lambda season,name,action:action())
    now=datetime.now(timezone.utc);year=now.year-int(now.month<7)
    teams=[{"team":{"id":i,"name":"Team"+str(i)}} for i in (1,2)]
    fixtures=[{"fixture":{"id":10,"timestamp":int(now.timestamp())-600,
                         "date":datetime.fromtimestamp(int(now.timestamp())-600,timezone.utc).isoformat(),
                         "status":{"short":"FT"}},"league":{"id":135,"season":year,"name":"Serie A"},
               "teams":{"home":{"id":1},"away":{"id":2}},"goals":{}}]
    service.fetch=MagicMock(side_effect=[(teams,"teams"),(fixtures,"fixtures")])
    return service,str(year)+"-"+str(year+1)


def test_every_dashboard_summary_is_part_of_a_refresh():
    service,season=recent()
    service.season(season)
    sections=[call.args[1] for call in service.stage.call_args_list]
    assert {"players","standings","topscorers","topassists","topyellowcards","topredcards",
            "team_statistics:1","team_statistics:2","recent_matches","half_statistics:10",
            "squad:1","transfers:1","coach:1","injuries"}<=set(sections)
    service.players.assert_called_once()
    service.fixture_details.assert_called_once()


@pytest.mark.parametrize("endpoint,params",[
    ("players",{"league":135,"season":2026}),("standings",{"season":2026}),
    ("teams/statistics",{"team":1}),("players/topscorers",{"season":2026}),
    ("players/squads",{"team":1}),("fixtures",{"league":135,"season":2026}),
    ("fixtures",{"ids":"10-11"}),("fixtures/statistics",{"fixture":10,"half":"true"})
])
def test_refresh_does_not_leave_one_live_summary_on_an_older_cache(endpoint,params):
    service,_=recent();service.recent_fixture_ids={10,11}
    assert service.cache_expired(endpoint,params,{"status":"complete","fetched_at":datetime.now(timezone.utc),"response":[]})


def test_empty_player_response_does_not_erase_previous_rankings():
    service=object.__new__(ApiFootballBulkService);service.fetch=MagicMock(return_value=([],"key"));service.store=MagicMock()
    with pytest.raises(BulkSectionError):
        service.players("2026-2027",{"league":135,"season":2026})
    service.store.put.assert_not_called()


def test_vt90_is_recomputed_by_the_final_workflow_stage():
    from app.services.import_workflow_executor import run_stage
    with patch("app.services.vt90_service.Vt90Service") as service:
        service.return_value.recompute.return_value={"rated":10}
        result=run_stage("vt90",{},"2026-2027")
    service.return_value.recompute.assert_called_once_with("2026-2027")
    assert result=={"status":"completed","result":{"rated":10}}


def test_empty_standings_response_does_not_erase_previous_table():
    service=object.__new__(ApiFootballBulkService);service.fetch=MagicMock(return_value=([],"key"));service.store=MagicMock()
    with pytest.raises(BulkSectionError):
        service.standings("2026-2027",{"league":135,"season":2026})
    service.store.put.assert_not_called()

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


def workflow(sources, fail=None):
    from app.services.import_workflow_executor import execute_workflow
    lock,reader=MagicMock(),MagicMock()
    lock.execute.return_value.scalar.return_value=True
    reader.execute.return_value.mappings.return_value.one.return_value={
        "status":"queued","season":"2026-2027","config":{"sources":sources}}
    first,second=MagicMock(),MagicMock()
    first.__enter__.return_value=lock;second.__enter__.return_value=reader
    storage=MagicMock();calls=[]
    def stage(key,config,season):
        calls.append(key)
        if key==fail:raise RuntimeError("test")
        return {"status":"completed"}
    with patch("app.services.import_workflow_executor.engine.connect",side_effect=[first,second]), \
         patch("app.services.import_workflow_executor.signal.signal"), \
         patch("app.services.import_workflow_executor.run_stage",side_effect=stage), \
         patch("app.services.import_workflow_executor.ResponseCache.clear_prefix"):
        execute_workflow(storage,"run")
    return calls,storage.update.call_args.kwargs


def test_preview_precedes_diretta_and_final_calculation_is_retained():
    calls,final=workflow(["api_football","sofascore","diretta","fantacalcio"])
    assert calls==["api_football","sofascore","vt90_preview","diretta","fantacalcio","vt90"]
    assert final["status"]=="completed"


def test_failed_core_source_skips_preview_but_does_not_skip_final():
    calls,final=workflow(["api_football","sofascore","diretta"],fail="sofascore")
    assert calls==["api_football","sofascore","diretta","vt90"]
    preview=next(s for s in final["stages"] if s["source"]=="vt90_preview")
    assert preview["status"]=="skipped"
    assert final["status"]=="partial"


def test_failed_final_stage_preserves_completed_preview():
    calls,final=workflow(["sofascore","diretta"],fail="vt90")
    assert calls==["sofascore","vt90_preview","diretta","vt90"]
    assert final["stages"][1]["status"]=="completed"
    assert final["status"]=="partial"


def test_api_only_refresh_keeps_single_final_calculation():
    calls,final=workflow(["api_football"])
    assert calls==["api_football","vt90"]


def test_preview_stores_same_model_without_publishing_votes():
    from app.services.import_workflow_executor import run_stage
    with patch("app.services.vt90_service.Vt90Service") as service:
        service.return_value.recompute.return_value={"rated":10}
        result=run_stage("vt90_preview",{},"2026-2027")
    service.return_value.recompute.assert_called_once_with("2026-2027")
    assert result["status"]=="completed"


def test_automated_diretta_keeps_matches_but_skips_injury_profiles():
    from app.services.import_workflow_executor import run_stage
    config=dict(delay=1,team_delay=2,team_limit=None,player_limit=None)
    with patch("app.services.import_workflow_executor.subprocess.run") as run:
        run.return_value.returncode=0
        assert run_stage("diretta",config,"2026-2027")["status"]=="completed"
    command=run.call_args.args[0]
    assert "--full" in command and "--skip-injuries" in command and "--incremental" in command

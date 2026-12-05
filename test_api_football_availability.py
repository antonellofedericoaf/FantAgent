"""Availability snapshots: fixture scope, missing data, identities and manual events."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
import pytest
from app.services.api_football_availability_service import ApiFootballAvailabilityService as Service, api_status


def sample():
    today = date.today()
    players = [{"id":1, "name":"Name Full", "team":"Milan", "status":"ACTIVE", "api_ids":{"123"}}]
    fixtures = [{"fixture":{"id":99, "date":today.isoformat()+"T20:45:00+01:00", "status":{"short":"NS"}},
                 "teams":{"home":{"name":"AC Milan"}, "away":{"name":"Genoa"}}}]
    notice = {"fixture":{"id":99}, "team":{"name":"Milan"},
              "player":{"id":123, "type":"Missing Fixture", "reason":"Knee Injury"}}
    snapshot = {"status":"complete", "fetched_at":datetime.now(timezone.utc), "response":[notice]}
    return players, fixtures, snapshot, today


def evaluate(mutator=None, history=None):
    players, fixtures, snapshot, today = sample()
    if mutator:
        mutator(players, fixtures, snapshot)
    return Service.evaluate(players, fixtures, snapshot, history or [], today)


def test_api_injury_has_source_and_exact_fixture():
    result = evaluate()
    state = result["statuses"]["Name Full"]
    assert state["status"] == "injured"
    assert state["source"] == "api_football"
    assert state["fixture_id"] == "99"
    assert result["history"][0]["days"] is None
    assert "inizio non fornito" in result["history"][0]["injury_type"]


@pytest.mark.parametrize("reason,kind,expected",[
    ("Red Cards","Missing Fixture","suspended"),
    ("Yellow Cards","Missing Fixture","suspended"),
    ("Knee Injury","Questionable","doubtful"),
    ("Personal Reasons","Missing Fixture","personal"),
    ("International duty","Missing Fixture","international_duty"),
    ("Unknown","Missing Fixture","not_called"),
])
def test_absences_are_not_all_injuries(reason,kind,expected):
    assert api_status({"type":kind,"reason":reason}) == expected


def test_old_fixture_absence_cannot_leak_into_next_match():
    def change(p,f,s):
        s["response"][0]["fixture"]["id"] = 98
    assert evaluate(change)["statuses"]["Name Full"]["status"] == "active"


def test_valid_empty_response_clears_previous_absence():
    def change(p,f,s):
        s.update(status="empty",response=[])
    assert evaluate(change)["statuses"]["Name Full"]["status"] == "active"


@pytest.mark.parametrize("mode",["error","stale","missing_fixture","unmapped","wrong_team","postponed"])
def test_failed_stale_or_uncovered_data_remains_unverified(mode):
    def change(p,f,s):
        if mode == "error":s["status"]="error"
        if mode == "stale":s["fetched_at"]-=timedelta(days=8)
        if mode == "missing_fixture":f.clear()
        if mode == "unmapped":p[0]["api_ids"]=set()
        if mode == "wrong_team":f[0]["teams"]["home"]["name"]="Inter"
        if mode == "postponed":f[0]["fixture"]["status"]["short"]="PST"
    assert evaluate(change)["statuses"] == {}


def test_unknown_open_history_does_not_override_current_recovery():
    today=date.today()
    history=[{"external_player_id":123,"payload":{"start":(today-timedelta(days=30)).isoformat(),
                                               "end":None,"type":"Knee Injury"}}]
    def change(p,f,s):s.update(status="empty",response=[])
    rows=evaluate(change,history)["history"]
    assert len(rows)==1 and rows[0]["active"] is False


def test_injury_stays_above_doubtful_but_suspension_has_priority():
    from app.services.player_availability_service import PlayerAvailabilityService
    db=MagicMock()
    with patch("app.services.player_availability_service.SessionLocal",return_value=db), \
         patch("app.services.player_availability_service.ApiFootballAvailabilityService") as api, \
         patch("app.services.player_availability_service.PlayerAvailabilityRepository") as manual:
        api.return_value.current_statuses.return_value={"Full":{"status":"injured","source":"api_football"}}
        manual.return_value.current_statuses.return_value={"Full":{"status":"doubtful","source":"manual"}}
        assert PlayerAvailabilityService().current_statuses("Milan")["Full"]["status"]=="injured"
        manual.return_value.current_statuses.return_value={"Full":{"status":"suspended","source":"manual"}}
        assert PlayerAvailabilityService().current_statuses("Milan")["Full"]["source"]=="manual"


def test_reader_resolves_canonical_identity_without_name_guessing():
    """Exercise PostgreSQL joins in an isolated schema with a renamed legacy alias."""
    import secrets
    from sqlalchemy import create_engine,text
    from app.database.connection import engine as real_engine
    schema="test_availability_"+secrets.token_hex(6)
    with real_engine.begin() as c:c.exec_driver_sql("CREATE SCHEMA "+schema)
    engine=create_engine(real_engine.url,connect_args={"options":"-csearch_path="+schema+",public"})
    try:
        with engine.begin() as c:
            for table in ("players","teams","player_merges","player_external_identities",
                          "api_football_responses","api_football_datasets"):
                c.exec_driver_sql("CREATE TABLE "+table+"(LIKE public."+table+" INCLUDING DEFAULTS)")
            c.exec_driver_sql("INSERT INTO teams(id,name) VALUES(900001,'Milan')")
            c.exec_driver_sql("""INSERT INTO players(id,name,status,team_id,external_source,external_id)
                VALUES(900001,'Name Full','ACTIVE',900001,'diretta','legacy'),
                (900002,'N. Full','MERGED',900001,'api_football','123')""")
            c.exec_driver_sql("INSERT INTO player_merges(id,source_player_id,target_player_id,reason) VALUES(900001,900002,900001,'availability regression')")
            c.exec_driver_sql("""INSERT INTO player_external_identities(id,player_id,source,external_id)
                VALUES(900001,900002,'api_football','123')""")
            import json
            players,fixtures,snapshot,today=sample()
            season=str(today.year-int(today.month<7))+"-"+str(today.year+int(today.month>=7))
            c.execute(text("""INSERT INTO api_football_responses(request_key,endpoint,parameters,response,status,fetched_at,record_count)
                VALUES('snapshot','injuries',CAST(:p AS JSONB),CAST(:r AS JSONB),'complete',:d,1)"""),
                {"p":json.dumps({"league":135,"season":int(season[:4])}),"r":json.dumps(snapshot["response"]),"d":snapshot["fetched_at"]})
            c.execute(text("""INSERT INTO api_football_datasets(id,league_id,season,kind,external_id,payload,request_key,temporal_scope)
                VALUES(900001,135,:s,'fixture','99',CAST(:r AS JSONB),'snapshot','season')"""),
                {"s":season,"r":json.dumps(fixtures[0])})
        result=Service(engine).load("AC Milan")
        assert result["statuses"]["Name Full"]["status"]=="injured"
        assert "N. Full" not in result["statuses"]
    finally:
        engine.dispose()
        with real_engine.begin() as c:c.exec_driver_sql("DROP SCHEMA "+schema+" CASCADE")

"""Conservative source selection, persistent retries and real change counting."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace
import json,secrets
import pytest
from sqlalchemy import create_engine,text
from sqlalchemy.orm import Session
from app.database.connection import engine as real_engine
from app.database.models import Match,Player,Appearance,PlayerExternalIdentity,Team,PlayerStat
from app.services.diretta_repair_service import DirettaRepairService,RepairPlan
from app.database.repositories import PlayerMatchRepository,FixtureRepository
from app.models.player_data import PlayerMatchData,FixtureData

NOW=datetime(2026,12,5,17,tzinfo=timezone.utc)

@pytest.fixture
def database():
    schema="test_diretta_repair_"+secrets.token_hex(6)
    with real_engine.begin() as c:c.exec_driver_sql("CREATE SCHEMA "+schema)
    engine=create_engine(real_engine.url,connect_args={"options":"-csearch_path="+schema+",public"})
    try:
        with engine.begin() as c:
            for table in ("players","teams","player_merges","player_external_identities",
                          "matches","appearances","match_team_lineups"):
                c.exec_driver_sql("CREATE TABLE "+table+"(LIKE public."+table+" INCLUDING DEFAULTS)")
            c.exec_driver_sql(Path("app/database/migrations/068_diretta_rating_rechecks.sql").read_text())
            c.exec_driver_sql("INSERT INTO teams(id,name) VALUES(900001,'Atalanta')")
            c.exec_driver_sql("""INSERT INTO matches(id,external_source,external_id,date,status,football_season,
                home_team,away_team,home_score,away_score,competition_scope)
                VALUES(900001,'diretta','current','05.12.26','completed','2026-2027','Atalanta','Inter',1,0,'club'),
                (900002,'diretta','old','01.10.26','completed','2026-2027','Atalanta','Inter',1,0,'club')""")
            entries=[]
            for i in range(13):
                pid=900001+i;ext=str(1000+i)
                c.execute(text("""INSERT INTO players(id,name,status,team_id,external_source,external_id)
                    VALUES(:p,:n,'ACTIVE',900001,'diretta',:e)"""),{"p":pid,"n":"Player "+str(i),"e":"d"+str(i)})
                for j,source in enumerate(("diretta","api_football")):
                    c.execute(text("""INSERT INTO player_external_identities(id,player_id,source,external_id)
                        VALUES(:id,:p,:s,:e)"""),{"id":900001+i*2+j,"p":pid,"s":source,"e":"d"+str(i) if j==0 else ext})
                c.execute(text("""INSERT INTO appearances(id,match_id,player_id,source,played,minutes,starter)
                    VALUES(:id,900001,:p,'api_football',:played,:minutes,:starter)"""),
                    {"id":900001+i,"p":pid,"played":i<12,"minutes":90 if i<11 else 20 if i==11 else 0,"starter":i<11})
                entries.append({"player":{"id":int(ext)},"substitute":i>=11,
                    "raw_api_football_statistics":{"games":{"substitute":i>=11,
                        "minutes":90 if i<11 else 20 if i==11 else None}}})
            c.execute(text("""INSERT INTO match_team_lineups(id,match_id,team_name,source,formation,confirmed,raw_data)
                VALUES(900001,900001,'Atalanta','api_football','3-4-3',TRUE,CAST(:r AS JSONB))"""),
                {"r":json.dumps({"players":entries})})
        with Session(engine) as db:
            roster=[SimpleNamespace(external_source="diretta",external_id="d"+str(i),profile_url="/p/"+str(i)) for i in range(13)]
            yield db,roster
    finally:
        engine.dispose()
        with real_engine.begin() as c:c.exec_driver_sql("DROP SCHEMA "+schema+" CASCADE")


def service(db,now=NOW):
    return DirettaRepairService(db,"2026-2027","Atalanta",now=now)


def test_old_gap_is_deferred_without_disabling_explicit_history(database):
    db,roster=database
    normal=service(db).plan({"current","old"},roster)
    assert set(normal.fixtures)=={"current"} and normal.deferred_history==1
    historical=service(db).plan({"current","old"},roster,history=True)
    assert set(historical.fixtures)=={"current","old"}
    # Forcing retry alone does not silently request a season of history.
    assert "old" not in service(db).plan({"old"},roster,force=True).fixtures


def test_complete_api_coverage_excludes_only_confirmed_unused_bench(database):
    db,roster=database
    plan=service(db).plan({"current"},roster)
    assert plan.api_narrowed==1
    assert plan.targets_for(roster[0])=={"current"}
    assert plan.targets_for(roster[11])=={"current"}
    assert plan.targets_for(roster[12])==set()


@pytest.mark.parametrize("damage",["missing_identity","missing_appearance","ambiguous_fixture","bad_starters","missing_source_minutes","malformed_lineup"])
def test_uncertain_api_evidence_falls_back_to_full_roster(database,damage):
    db,roster=database
    if damage=="missing_identity":
        db.execute(text("DELETE FROM player_external_identities WHERE source='api_football' AND external_id='1000'"))
    elif damage=="missing_appearance":
        db.execute(text("DELETE FROM appearances WHERE id=900001"))
    elif damage=="ambiguous_fixture":
        db.execute(text("""INSERT INTO match_team_lineups(id,match_id,team_name,source,formation,confirmed,raw_data)
            SELECT 900002,match_id,team_name,source,formation,confirmed,raw_data FROM match_team_lineups WHERE id=900001"""))
    elif damage=="bad_starters":
        db.execute(text("UPDATE match_team_lineups SET raw_data=jsonb_set(raw_data,'{players,0,substitute}','true')"))
    elif damage=="missing_source_minutes":
        db.execute(text("UPDATE match_team_lineups SET raw_data=raw_data #- '{players,12,raw_api_football_statistics,games,minutes}'"))
    else:
        db.execute(text("""UPDATE match_team_lineups SET raw_data='{"players":"invalid"}'::jsonb"""))
    db.commit()
    plan=service(db).plan({"current"},roster)
    assert plan.api_narrowed==0
    assert all(plan.targets_for(p)=={"current"} for p in roster)


def test_retry_state_survives_new_service_and_manual_force_bypasses_wait(database):
    db,roster=database;s=service(db);plan=s.plan({"current"},roster)
    successful={str(p.external_id):plan.targets_for(p) for p in roster if plan.targets_for(p)}
    s.finish(plan,roster,successful,[],set())
    stored=db.execute(text("SELECT status,attempts FROM diretta_rating_checks")).one()
    assert tuple(stored)==("incomplete",1)  # API rows alone do not prove Diretta availability.
    next_plan=service(db,NOW+timedelta(minutes=30)).plan({"current"},roster)
    assert not next_plan.fixtures and next_plan.deferred_cooldown==1
    assert service(db).plan({"current"},roster,force=True).fixtures
    assert service(db,NOW+timedelta(hours=2)).plan({"current"},roster).fixtures


def test_provider_unavailable_requires_actual_own_participation_and_backs_off(database):
    db,roster=database
    for i in range(12):
        db.add(Appearance(id=910001+i,match_id=900001,player_id=900001+i,source="diretta",played=True,minutes=90,rating=None))
    db.commit()
    current=NOW
    for attempt,hours in enumerate((1,6,24,168),1):
        s=service(db,current);plan=s.plan({"current"},roster)
        s.finish(plan,roster,{p.external_id:plan.targets_for(p) for p in roster},[],set())
        stored=db.execute(text("SELECT status,attempts,next_check_at,checked_at FROM diretta_rating_checks")).mappings().one()
        assert stored["status"]=="unavailable" and stored["attempts"]==attempt
        assert stored["next_check_at"]-stored["checked_at"]==timedelta(hours=hours)
        current=stored["next_check_at"]+timedelta(seconds=1)


def test_partial_collection_is_not_declared_provider_unavailable(database):
    db,roster=database;s=service(db);plan=s.plan({"current"},roster)
    s.finish(plan,roster,{"d0":{"current"}},[],set(),limited=True)
    assert db.execute(text("SELECT status FROM diretta_rating_checks")).scalar()=="incomplete"


def test_changed_participation_reopens_check_before_its_old_deadline(database):
    db,roster=database;s=service(db);plan=s.plan({"current"},roster)
    s.finish(plan,roster,{p.external_id:plan.targets_for(p) for p in roster},[],set())
    db.execute(text("UPDATE appearances SET played=TRUE,minutes=2 WHERE player_id=900013"))
    db.commit()
    changed=service(db,NOW+timedelta(minutes=1)).plan({"current"},roster)
    assert changed.fixtures and changed.targets_for(roster[12])=={"current"}
    assert changed.attempts["current"]==0


def test_identical_replays_do_not_issue_updates_or_report_changed_rows():
    from sqlalchemy import event
    engine=create_engine("sqlite://")
    Team.metadata.create_all(engine,tables=[t.__table__ for t in (Team,Player,Match,Appearance,PlayerStat)])
    updates=[]
    event.listen(engine,"before_cursor_execute",lambda c,cursor,statement,parameters,context,many:
                 updates.append(statement) if statement.lstrip().upper().startswith("UPDATE ") else None)
    with Session(engine) as db:
        db.add(Team(id=1,name="Atalanta"))
        db.add(Player(id=1,name="Player",team_id=1))
        db.commit()
        data=PlayerMatchData("m","05.12.26","Serie A","2026-2027","2026-2027","official",False,
                            "Atalanta","Inter",1,0,rating=7,minutes=90,played=True,goals=1,raw_stats={"value":1})
        repo=PlayerMatchRepository(db)
        assert repo.save_all(1,[data])==(1,0)
        db.commit();updates.clear()
        assert repo.save_all(1,[data])==(0,0) and repo.unchanged==1
        db.commit()
        assert not updates
        data.rating=7.5
        assert repo.save_all(1,[data])==(0,1)
        db.commit()
        assert any("appearances" in q for q in updates)
    engine.dispose()


def test_target_filter_runs_before_event_enrichment():
    from unittest.mock import MagicMock
    from app.collectors.diretta.player_collector import PlayerCollector
    collector=PlayerCollector();collector.browser=MagicMock()
    player=SimpleNamespace(matches=[
        SimpleNamespace(external_match_id="wanted",season="2026-2027"),
        SimpleNamespace(external_match_id="unrelated",season="2026-2027")])
    collector._collect_initial_page=MagicMock(return_value=player)
    collector._can_skip_pagination=MagicMock(return_value=True)
    collector._matches_filters=MagicMock(return_value=True)
    collector._enrich_match_events=MagicMock()
    collector.collect(player,season="2026-2027",target_match_ids={"wanted"})
    assert [m.external_match_id for m in collector._enrich_match_events.call_args.args[0].matches]==["wanted"]


def test_repair_options_are_strict_booleans_and_persisted():
    from app.services.import_automation_service import validate_config
    result=validate_config({"sources":["diretta"],"diretta_history_repair":True,"diretta_force_ratings":True})
    assert result["diretta_history_repair"] and result["diretta_force_ratings"]
    for key in ("diretta_history_repair","diretta_force_ratings"):
        with pytest.raises(ValueError):validate_config({"sources":["diretta"],key:"true"})

def test_out_of_season_result_never_reopens_a_roster(database):
    db,roster=database
    db.execute(text("UPDATE matches SET football_season='2025-2026' WHERE external_id='old'"))
    db.commit()
    assert not service(db).plan({"old"},roster,history=True,force=True).fixtures


def test_window_uses_italian_fixture_date_after_midnight(database):
    db,roster=database
    midnight=datetime(2026,12,4,23,30,tzinfo=timezone.utc)
    assert service(db,midnight).plan({"current"},roster).fixtures

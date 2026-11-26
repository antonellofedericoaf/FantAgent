from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import pytest
from sqlalchemy import text
from app.database.connection import engine
from app.services.player_identity_service import PlayerIdentityService,match_strength,resolve_player_id
from app.services.canonical_player_merge_service import CanonicalPlayerMergeService


def person(pid,name,source="diretta",team=1):
    return {"id":pid,"name":name,"external_source":source,"team_id":team,"status":"ACTIVE","external_id":str(pid),"position":"midfielder"}


def test_full_profile_unifies_reversed_names_but_not_initials_alone():
    profile={"firstname":"Lewis","lastname":"Ferguson","name":"L. Ferguson"}
    assert match_strength(profile,"Ferguson Lewis")==3
    assert match_strength(profile,"Ferguson Evan")==0
    assert match_strength({"name":"L. Ferguson"},"Ferguson Lewis",True)==0
    players=[person(1,"Ferguson Lewis"),person(2,"L. Ferguson","api_football"),person(3,"Evan Ferguson","sofascore",2)]
    plan=PlayerIdentityService.plan(players,[{"player_id":2,"source":"api_football","external_id":"44"}],{"44":{"payload":profile}})
    assert plan['clusters'][0]['canonical_id']==1 and plan['clusters'][0]['source_ids']==[2]


def test_middle_names_and_accents_do_not_create_another_person():
    assert match_strength({"firstname":"Evan Joe","lastname":"Ferguson"},"Ferguson Evan")==2
    assert match_strength({"firstname":"João","lastname":"Mário"},"Mario Joao")==3
    assert match_strength({"firstname":"Mario","lastname":"Rossi"},"Marco Rossi",True)==0


def test_two_different_api_identities_are_not_merged():
    players=[person(1,"Ferguson Lewis"),person(2,"L. Ferguson","api_football"),person(3,"L. Ferguson","api_football")]
    profiles={str(i):{"payload":{"firstname":"Lewis","lastname":"Ferguson"}} for i in [44,55]}
    identities=[{"player_id":pid,"source":"api_football","external_id":external} for pid,external in [(2,"44"),(3,"55")]]
    assert PlayerIdentityService.plan(players,identities,profiles)['clusters']==[]


@pytest.fixture
def isolated_merge(tmp_path):
    with engine.connect() as c:
        tx=c.begin()
        try:
            schema='identity_test_'+uuid4().hex
            c.exec_driver_sql('CREATE SCHEMA '+schema);c.exec_driver_sql('SET LOCAL search_path TO '+schema+',public')
            c.exec_driver_sql("""CREATE TABLE players(id SERIAL PRIMARY KEY,name TEXT,team_id INTEGER,status TEXT,external_source TEXT,external_id TEXT,position TEXT);
             CREATE TABLE appearances(id SERIAL PRIMARY KEY,player_id INTEGER REFERENCES players(id),match_id INTEGER,source TEXT,minutes INTEGER,UNIQUE(match_id,player_id,source));
             CREATE TABLE appearance_advanced_stats(id SERIAL PRIMARY KEY,appearance_id INTEGER REFERENCES appearances(id),source TEXT,rating NUMERIC,raw_stats JSONB,collected_at TIMESTAMPTZ,UNIQUE(appearance_id,source));
             CREATE TABLE player_external_identities(id SERIAL PRIMARY KEY,player_id INTEGER REFERENCES players(id),source TEXT,external_id TEXT,UNIQUE(player_id,source),UNIQUE(source,external_id));
             CREATE TABLE player_merges(id SERIAL PRIMARY KEY,source_player_id INTEGER UNIQUE REFERENCES players(id),target_player_id INTEGER REFERENCES players(id),reason TEXT,details JSON,merged_at TIMESTAMP);
             CREATE TABLE api_football_datasets(id SERIAL PRIMARY KEY,local_player_id INTEGER REFERENCES players(id),payload JSONB);
             CREATE TABLE api_football_roster_changes(id SERIAL PRIMARY KEY,player_id INTEGER REFERENCES players(id));
             INSERT INTO players VALUES(1,'Ferguson Lewis',1,'INACTIVE','diretta','old','midfielder'),(2,'L. Ferguson',1,'ACTIVE','api_football','44','midfielder');
             INSERT INTO appearances VALUES(11,1,9,'diretta',90),(12,1,10,'api_football',45),(21,2,10,'api_football',90),(22,2,11,'api_football',87);
             INSERT INTO appearance_advanced_stats VALUES(31,21,'api_football',7.2,'{"goals":1}','2026-11-17'),(32,12,'api_football',NULL,'{"saves":2}','2025-11-17'),(33,22,'api_football',7.1,'{}','2026-11-17');
             INSERT INTO player_external_identities(player_id,source,external_id) VALUES(2,'api_football','44');
             INSERT INTO api_football_datasets(local_player_id,payload) VALUES(2,'{"player":{"id":44}}');
             INSERT INTO api_football_roster_changes(player_id) VALUES(2);""")
            @contextmanager
            def borrowed():
                with c.begin_nested():yield c
            service=CanonicalPlayerMergeService(SimpleNamespace(begin=borrowed,connect=borrowed))
            service.ALLOWED={'players','appearances','appearance_advanced_stats','player_external_identities','player_merges','api_football_datasets','api_football_roster_changes'}
            service.ROOT=tmp_path
            plan={'clusters':[{'canonical_id':1,'source_ids':[2],'api_id':'44','reason':'test_profile'}]}
            yield c,service,plan
        finally:tx.rollback()



def test_merge_preserves_graph_stats_aliases_and_audit(isolated_merge):
    c,service,plan=isolated_merge
    result=service.apply(plan);assert result['merged']==1
    assert c.execute(text('SELECT COUNT(*) FROM appearances')).scalar()==3
    assert c.execute(text('SELECT COUNT(*) FROM appearances WHERE player_id<>1')).scalar()==0
    assert c.execute(text('SELECT minutes FROM appearances WHERE id=12')).scalar()==90
    assert c.execute(text('SELECT COUNT(*) FROM appearance_advanced_stats')).scalar()==2
    stats=c.execute(text('SELECT raw_stats,rating FROM appearance_advanced_stats WHERE appearance_id=12')).one()
    assert stats.raw_stats=={'goals':1,'saves':2} and float(stats.rating)==7.2
    assert resolve_player_id(c,2)==1
    assert c.execute(text('SELECT local_player_id FROM api_football_datasets')).scalar()==1
    assert c.execute(text('SELECT player_id FROM api_football_roster_changes')).scalar()==2
    assert service.apply({'clusters':[]})['merged']==0
    assert Path(result['backup']['backup']).is_file()


def test_conflicting_provider_identity_rolls_back_every_change(isolated_merge):
    c,service,plan=isolated_merge
    c.exec_driver_sql("INSERT INTO player_external_identities(player_id,source,external_id) VALUES(1,'api_football','99')")
    with pytest.raises(ValueError,match='identita'):service.apply(plan)
    assert c.execute(text('SELECT player_id FROM appearances WHERE id=21')).scalar()==2
    assert c.execute(text('SELECT COUNT(*) FROM player_merges')).scalar()==0


def test_compound_names_require_full_tokens_unique_club_context_and_no_initials():
    kalulu={'firstname':'Pierre Kazeye Rommel','lastname':'Kalulu Kyatengwa','name':'P. Kalulu'}
    ramon={'firstname':'Jacobo Ramón','lastname':'Naveros','name':'J. Ramon'}
    assert match_strength(kalulu,'Kalulu Pierre',True)==1
    assert match_strength(kalulu,'Pierre Kalulu',True)==1
    assert match_strength(ramon,'Ramon Jacobo',True)==1
    assert match_strength(kalulu,'P. Kalulu',True)==0
    assert match_strength(kalulu,'Kalulu Pierre',False)==0
    assert match_strength(kalulu,'Kalulu Paul',True)==0
    assert match_strength(kalulu,'Kalulu Pierre Marie',True)==0
    players=[person(1,'Kalulu Pierre'),person(2,'Pierre Kalulu','sofascore'),person(3,'P. Kalulu','api_football')]
    plan=PlayerIdentityService.plan(players,[{'player_id':3,'source':'api_football','external_id':'162188'}],{'162188':{'payload':kalulu}})
    assert plan['clusters'][0]['canonical_id']==1 and plan['clusters'][0]['source_ids']==[2,3]

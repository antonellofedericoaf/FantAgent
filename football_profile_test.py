"""Regression checks for alias resolution, archive filtering and one player overview."""
from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import text
from app.database.connection import engine
from app.services.football_data_service import FootballDataService, profile_identity, safe_photo, season_year
from app.services.player_profile_service import PlayerProfileService, choose_matches, summarize


def test_photo_urls_are_public_provider_images_only():
    assert safe_photo('https://media.api-sports.io/football/players/44814.png')
    for value in ['javascript:alert(1)', 'https://evil.test/a.png', 'http://media.api-sports.io/football/players/1.png', 'https://media.api-sports.io/football/players/1.png?key=secret',None]:
        assert safe_photo(value) is None


def test_birth_date_replaces_stale_provider_age():
    p=profile_identity({'firstname':'Lewis','lastname':'Ferguson','birth':{'date':'1999-08-24'},'age':1},'L. Ferguson')
    assert p['name']=='Lewis Ferguson' and p['age']!=1
    assert profile_identity({'birth':{'date':'not-a-date'}},'Unknown')['age'] is None
    assert profile_identity({'birth':{'date':'2999-01-01'}},'Unknown')['age'] is None


def test_missing_values_and_bench_are_not_zero_ratings_or_appearances():
    summary=summarize([{'played':True,'starter':True,'minutes':80,'rating':7.0,'goals':None},
                       {'played':True,'minutes':None,'rating':None,'goals':None},
                       {'played':False,'minutes':0,'rating':0,'goals':0}])
    assert summary['appearances']==2 and summary['rating']==7 and summary['rating_samples']==1
    assert summary['goals'] is None and summary['minutes']==80 and summary['minutes_samples']==1


def test_legacy_calendar_does_not_double_count_authoritative_matches():
    api={'source':'api_football','match_id':1,'competition':'Serie A','kickoff_at':'2026-11-01'}
    legacy={'source':'diretta','match_id':3,'competition':'Serie A','kickoff_at':'2026-11-02'}
    europe={'source':'diretta','match_id':4,'competition':'Europa League','kickoff_at':'2026-11-03'}
    chosen,archive=choose_matches([api,legacy,europe])
    assert chosen==[europe,api] and archive==[legacy]
    assert choose_matches([legacy])[0]==[legacy]


@pytest.fixture
def archive():
    with engine.connect() as c:
        transaction=c.begin()
        try:
            schema='football_profile_test_'+uuid4().hex
            c.exec_driver_sql('CREATE SCHEMA '+schema)
            c.exec_driver_sql('SET LOCAL search_path TO '+schema+',public')
            for table in ['players','teams','matches','appearances','appearance_advanced_stats','player_stats','player_merges',
                          'player_external_identities','match_external_identities','match_team_lineups','player_availability_events','api_football_datasets','api_football_responses','player_injuries',
                          'fantacalcio_quotation_snapshots','fantacalcio_stat_snapshots','fantacalcio_import_runs']:
                c.exec_driver_sql('CREATE TABLE '+table+' (LIKE public.'+table+')')
            c.exec_driver_sql("""INSERT INTO teams(id,name) VALUES(1,'Test Club');
                INSERT INTO players(id,name,team_id,status) VALUES(1,'Ferguson Lewis',1,'ACTIVE'),(2,'L. Ferguson',1,'MERGED');
                INSERT INTO player_merges(id,source_player_id,target_player_id,reason,merged_at) VALUES(1,2,1,'test',NOW());
                INSERT INTO player_external_identities(id,player_id,source,external_id,last_seen_at) VALUES(1,1,'api_football','44',NOW());
                INSERT INTO api_football_datasets(id,league_id,season,kind,external_id,external_player_id,local_player_id,temporal_scope,payload,imported_at)
                VALUES(1,135,'2026-2027','player_profile','44',44,1,'current_snapshot','{"firstname":"Lewis","lastname":"Ferguson","name":"L. Ferguson"}',NOW()),
                (2,135,'2026-2027','player_season','44:1',44,1,'season','{"player":{"id":44,"name":"L. Ferguson"},"statistics":{"games":{"minutes":90}}}',NOW()),
                (3,135,'2025-2026','player_season','44:1',44,1,'season','{"player":{"id":44}}',NOW());""")
            @contextmanager
            def connect():
                with c.begin_nested():
                    yield c
            yield c, SimpleNamespace(connect=connect)
        finally:
            transaction.rollback()


def test_canonical_and_old_id_share_one_profile(archive):
    _,connection=archive
    service=PlayerProfileService(connection)
    first=service.get('2026-2027',player_id=1)
    assert service.get('2026-2027',player_id=2)==first
    assert service.get('2026-2027',external_id=44)==first
    assert first['id']==first['player']['id']==1 and first['player']['name']=='Lewis Ferguson'
    assert len(first['datasets'])==2 and first['seasons']==['2026-2027','2025-2026']


def test_archive_search_uses_canonical_name_and_literal_wildcards(archive):
    _,connection=archive;service=FootballDataService(connection)
    assert service.browse('2026-2027','player_season',query='Ferguson Lewis')['total']==1
    assert service.browse('2026-2027','player_season',query="%' OR TRUE --")['total']==0
    assert service.browse('2026-2027','player_season',query='%')['total']==0
    row=service.browse('2026-2027','player_season',player_id=2)['rows'][0]
    assert row['player_id']==1 and row['api_player_id']==44
    assert service.catalog('2025-2026')['kinds'][0]['records']==1
    with pytest.raises(ValueError):service.browse('2026-2027','saas_users')
    with pytest.raises(ValueError):service.browse('2026-2027','player_season',page_size=1000)
    with pytest.raises(ValueError):season_year('2026-2028')


def test_new_abbreviated_provider_identity_reuses_full_legacy_name(archive):
    from sqlalchemy.orm import Session
    from app.database.models import Match
    from app.services.api_football_import_service import ApiFootballImportService
    c,_=archive
    c.exec_driver_sql("""DELETE FROM player_external_identities;
        DELETE FROM api_football_datasets;
        CREATE SEQUENCE identity_fixture_sequence START WITH 100;
        ALTER TABLE player_external_identities ALTER COLUMN id SET DEFAULT nextval('identity_fixture_sequence');
        INSERT INTO api_football_datasets(id,league_id,season,kind,external_id,external_player_id,temporal_scope,payload,imported_at)
          VALUES(1,135,'2026-2027','player_profile','55',55,'current_snapshot','{"firstname":"Lewis","lastname":"Ferguson"}',NOW());
        INSERT INTO matches(id,status,date,football_season,home_team,away_team,competition) VALUES(100,'completed','17.11.26','2026-2027','Test Club','Opponent','Serie A');
        INSERT INTO appearances(id,match_id,player_id,source) VALUES(101,100,1,'api_football');
        INSERT INTO appearance_advanced_stats(id,appearance_id,source,raw_stats,collected_at) VALUES(201,101,'api_football','{}',NOW());""")
    def no_network(*args,**kwargs):
        raise AssertionError('The full profile is already in the local archive.')
    service=ApiFootballImportService(collector=SimpleNamespace(client=SimpleNamespace(get=no_network)))
    with Session(bind=c,join_transaction_mode='create_savepoint') as db:
        result=service._save_players(db,db.get(Match,100),'Test Club',{'players':[
            {'player':{'id':55,'name':'L. Ferguson'},'position':'M','statistics':{'minutesPlayed':90,'rating':7.2}}
        ]})
        db.flush()
        assert result=={'saved':1,'with_statistics':1}
        assert c.execute(text('SELECT COUNT(*) FROM players')).scalar()==2
        assert c.execute(text("SELECT player_id FROM player_external_identities WHERE external_id='55'")).scalar()==1
        assert c.execute(text('SELECT minutes FROM appearances WHERE id=101')).scalar()==90


def test_same_competition_with_country_suffix_is_one_group():
    rows=[{'source':'api_football','match_id':1,'competition':'Serie A','kickoff_at':'2026-11-01'},
          {'source':'api_football','match_id':2,'competition':'Serie A (Italia)','kickoff_at':'2026-11-02'}]
    matches,_=choose_matches(rows)
    assert {r['competition'] for r in matches}=={'Serie A'}
    assert rows[1]['competition']=='Serie A (Italia)'


def test_team_filter_for_profiles_uses_selected_season_membership(archive):
    c,connection=archive
    c.exec_driver_sql("UPDATE api_football_datasets SET external_team_id=501 WHERE kind='player_season' AND season='2026-2027'")
    service=FootballDataService(connection)
    assert service.browse('2026-2027','player_profile',team_id=501)['total']==1
    assert service.browse('2026-2027','player_profile',team_id=502)['total']==0
    assert service.browse('2025-2026','player_season',team_id=501)['total']==0

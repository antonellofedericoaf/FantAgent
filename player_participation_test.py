import json
from app.services.player_participation_service import PlayerParticipationService as Participation, absence_summary
from app.services.player_match_bonus_service import match_bonus_counts
from app.services.player_profile_service import PlayerProfileService,choose_matches
from football_profile_test import archive


def game(**changes):
    return {'played':False,'on_bench':False,'api_fixture_id':'9','kickoff_at':'2026-11-01T18:00:00Z','competition':'Serie A','lineup_complete':True,**changes}


def test_bench_is_distinct_from_missing_squad_and_unknown_coverage():
    assert Participation.classify(game(on_bench=True),[],[],[],[])[0]=='bench'
    assert Participation.classify(game(),[],[],[],[])[0]=='not_in_squad'
    assert Participation.classify(game(lineup_complete=False),[],[],[],[])[0]=='unknown'
    assert Participation.classify(game(played=True),[],[],[],[])==(None,None)


def test_injury_and_suspension_require_fixture_or_dated_evidence():
    report={'kind':'injury','payload':{'fixture':{'id':9},'player':{'type':'Missing Fixture','reason':'Ankle Injury'}}}
    assert Participation.classify(game(),[report],[],[],[])[0]=='injury'
    report['payload']['player']['reason']='Suspended'
    assert Participation.classify(game(),[report],[],[],[])[0]=='suspended'
    report['payload']['player']['type']='Questionable'
    assert Participation.classify(game(),[report],[],[],[])[0]=='not_in_squad'
    injury={'start_date':'2026-09-01','end_date':None,'injury_type':'Ankle'}
    assert Participation.classify(game(),[],[injury],[],[])[0]=='injury'
    assert Participation.classify(game(),[],[injury],[],['2026-10-01'])[0]=='not_in_squad'


def test_league_suspension_is_not_applied_to_european_match_same_day():
    event={'source':'lega_serie_a','status':'suspended','start_date':'2026-11-01','end_date':'2026-11-01'}
    assert Participation.classify(game(),[],[],[event],[])[0]=='suspended'
    assert Participation.classify(game(competition='Europa League'),[],[],[event],[])[0]=='not_in_squad'


def test_transfer_bounds_do_not_count_matches_before_arrival_or_after_departure():
    transfers=[{'date':'2026-08-20','teams':{'in':{'name':'Test Club'},'out':{'name':'Old'}}},
               {'date':'2027-01-05','teams':{'in':{'name':'New'},'out':{'name':'Test Club'}}}]
    assert not Participation.active_team('Test Club','2026-08-01',transfers)
    assert Participation.active_team('Test Club','2026-09-01',transfers)
    assert not Participation.active_team('Test Club','2027-01-06',transfers)


def test_unknown_coverage_is_not_counted_as_a_confirmed_missed_game():
    summary=absence_summary([game(attendance_status='injury'),game(on_bench=True),game(played=None,attendance_status='unknown'),game(played=True)])
    assert summary=={'missed':2,'injury':1,'suspended':0,'bench':1,'not_in_squad':0,'unknown':1}


def test_penalty_goal_is_a_subset_and_own_goal_is_not_a_scored_goal():
    row={'api_fixture_id':9,'goals':2,'assists':1,'raw_stats':{'api_football':{'penalty':{'scored':1},'goals':{'conceded':3},'games':{'position':'F'}}}}
    events=[{'kind':'fixture_event','fixture_id':9,'payload':{'type':'Goal','detail':detail}} for detail in ['Normal Goal','Penalty','Own Goal']]
    result=match_bonus_counts(row,events)
    assert result['goals']==2 and result['penalty_goals']==1 and result['own_goals']==1
    assert result['assists']==1 and result['goals_conceded'] is None
    row['raw_stats']['api_football']['games']['position']='G'
    row['raw_stats']['api_football']['penalty']['saved']=1
    result=match_bonus_counts(row,events)
    assert result['goals_conceded']==3 and result['penalties_saved']==1
    assert match_bonus_counts({},[])['goals'] is None


def test_full_api_calendar_keeps_unmatched_legacy_out_of_primary_summary():
    api={'source':'api_football','match_id':1,'competition':'Serie A','kickoff_at':'2026-11-01'}
    old={'source':'diretta','match_id':2,'competition':'Europa League','kickoff_at':'2026-11-02'}
    assert choose_matches([api,old],api_calendar=True)==([api],[old])


def test_profile_adds_bench_absence_and_unknown_games_without_fabricating_minutes(archive):
    c,connection=archive
    c.exec_driver_sql("""INSERT INTO matches(id,date,kickoff_at,status,football_season,competition,competition_scope,home_team,away_team)
        VALUES(100,'01.11.26','2026-11-01T18:00:00Z','completed','2026-2027','Serie A','club','Test Club','Opponent'),
              (101,'08.11.26','2026-11-08T18:00:00Z','completed','2026-2027','Serie A','club','Test Club','Opponent');
        INSERT INTO match_external_identities(id,match_id,source,external_id,matched_by,last_seen_at) VALUES(100,100,'api_football','900','test',NOW()),(101,101,'api_football','901','test',NOW());
        INSERT INTO appearances(id,match_id,player_id,source,played,on_bench,starter) VALUES(100,100,1,'api_football',FALSE,TRUE,FALSE);""")
    lineup={'players':[{'player':{'id':n},'substitute':False} for n in range(100,111)]}
    from sqlalchemy import text
    c.execute(text("INSERT INTO match_team_lineups(id,match_id,team_name,source,raw_data,collected_at,confirmed) VALUES(100,100,'Test Club','api_football',CAST(:raw AS JSON),NOW(),TRUE)"),{'raw':json.dumps(lineup)})
    p=PlayerProfileService(connection).get('2026-2027',player_id=1)
    assert len(p['matches'])==2 and p['summary']['appearances']==0 and p['summary']['minutes'] is None
    counts=p['summary']['absence_summary']
    assert counts['missed']==1 and counts['bench']==1 and counts['unknown']==1
    payload={'fixture':{'id':901},'player':{'type':'Missing Fixture','reason':'Ankle Injury'}}
    c.execute(text("""INSERT INTO api_football_datasets(id,league_id,season,kind,external_id,external_player_id,local_player_id,temporal_scope,payload,imported_at)
        VALUES(50,135,'2026-2027','injury','44:901',44,1,'season',CAST(:payload AS JSONB),NOW())"""),{'payload':json.dumps(payload)})
    p=PlayerProfileService(connection).get('2026-2027',player_id=1)
    counts=p['summary']['absence_summary']
    assert counts['missed']==2 and counts['injury']==1 and counts['unknown']==0


def test_missing_keeper_conceded_is_recovered_only_for_confirmed_full_match():
    row={'played':True,'starter':True,'minutes':90,'duration_minutes':'90','player_team':'Monza','home_team':'Monza','away_team':'Napoli','home_score':1,'away_score':4,
         'raw_stats':{'api_football':{'games':{'position':'G'},'goals':{'conceded':None},'cards':{'red':0}}}}
    assert match_bonus_counts(row,[])['goals_conceded']==4
    row.update(player_team='Napoli')
    assert match_bonus_counts(row,[])['goals_conceded']==1
    row['minutes']=45
    assert match_bonus_counts(row,[])['goals_conceded'] is None
    row.update(minutes=90,duration_minutes=None)
    assert match_bonus_counts(row,[])['goals_conceded'] is None
    row.update(duration_minutes=120)
    assert match_bonus_counts(row,[])['goals_conceded'] is None
    row.update(duration_minutes=90)
    row['raw_stats']['api_football']['cards']['red']=1
    assert match_bonus_counts(row,[])['goals_conceded'] is None

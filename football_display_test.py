"""Data correctness and access checks for the club/player presentation views."""
from unittest.mock import patch
import pytest
from fastapi import HTTPException
from app.services.football_display_service import FootballDisplayService, player_statistics, percentage, quotation_changes, season_players
from main_plan_integration_test import request, BASIC, PREMIUM, main


def test_ratios_require_known_valid_counts():
    assert percentage(3, 8) == 37.5
    for part,total in [(0,0),(None,5),(5,None),(8,3),(-1,3),(True,3)]:
        assert percentage(part,total) is None
    m=player_statistics({'shots':{'total':4,'on':3},'passes':{'total':50,'accuracy':'43'},'duels':{'total':10,'won':7},'tackles':{'blocks':2}}, {'passes_completed':40})
    assert m['shots_on_target_percentage']==75 and m['pass_accuracy_percentage']==86
    assert m['duels_lost']==3 and m['duels_won_percentage']==70
    assert m['blocks']==2 and m['clearances'] is None


def test_accuracy_uses_requested_completed_pass_convention():
    m=player_statistics({'passes':{'total':50,'accuracy':'43'}})
    assert m['passes_completed']==43 and m['passes_failed']==7 and m['pass_accuracy_percentage']==86
    for raw in [86,None,'N/A','150%']:
        m=player_statistics({'passes':{'total':50,'accuracy':raw}})
        assert m['passes_completed'] is None and m['pass_accuracy_percentage'] is None


def test_quote_history_keeps_baseline_and_only_real_changes():
    rows=[{'classic_current':10,'mantra_current':11,'captured_at':'2026-01-01'},
          {'classic_current':10,'mantra_current':11,'captured_at':'2026-01-02'},
          {'classic_current':12,'mantra_current':11,'captured_at':'2026-01-03'},
          {'classic_current':12,'mantra_current':12,'captured_at':'2026-01-04'}]
    result=quotation_changes(rows)
    assert len(result)==3 and result[0]['initial']
    assert result[1]['classic_delta']==2 and result[2]['classic_delta']==0
    assert all('matchday' not in r for r in result)


def test_combined_ranking_aggregates_club_spells_not_separate_top_twenty():
    def row(pid,team,goals,assists,league=135):
        return {'external_player_id':pid,'local_player_id':pid+100,'payload':{'player':{'id':pid,'name':str(pid)},'statistics':{'league':{'id':league},'team':{'name':team},'goals':{'total':goals,'assists':assists}}}}
    players=season_players([row(1,'A',2,3),row(1,'B',1,1),row(2,'A',4,None),row(3,'A',5,1,2)])
    assert len(players)==2
    assert players[0]['contributions']==7 and players[0]['teams']==['A','B']
    assert players[1]['contributions'] is None


@pytest.mark.parametrize('season',['2026-2027','2025-2026'])
def test_live_archive_team_scope_roster_and_own_match_statistics(season):
    service=FootballDisplayService();catalog=service.catalog(season)
    assert len(catalog['teams'])==20
    team=service.team(season,catalog['teams'][0]['api_team_id'])
    assert team['roster'] and len({r['api_player_id'] for r in team['roster']})==len(team['roster'])
    for fixture in team['matches']:
        assert fixture['teams'][fixture['own_side']]['id']==team['api_team_id']
    season_data=service.season(season)
    assert len(season_data['standings'])==20
    for rows in season_data['leaderboards'].values():
        assert len({r['api_player_id'] for r in rows})==len(rows)
    with pytest.raises(ValueError):service.team(season,999999999)
    with pytest.raises(ValueError):service.catalog('2026-2028')


@pytest.fixture
def isolated_page_policy():
    from app.services.site_access_service import SiteAccessService
    pages=SiteAccessService.defaults()
    for permissions in pages.values():permissions["guest"]=False
    config={"pages":pages,"revision":1,"guest_profile_limit":0,"trial_enabled":False,"trial_days":7}
    # The test describes registered reads, independently of live admin settings or Clerk.
    with patch.object(SiteAccessService,"get",return_value=config),patch.object(main.AuthService,"provider",return_value="local"):
        yield


@pytest.mark.parametrize('url',['/api/football/teams?season=2026-2027','/api/football/season?season=2026-2027','/api/football/teams/489/profile?season=2026-2027'])
def test_new_endpoints_keep_auth_and_basic_read_access(url, isolated_page_policy):
    assert request(url,user=None)[0]==401
    for user in [BASIC,PREMIUM,{**PREMIUM,'role':'admin'}]:
        status,data=request(url,user=user)
        assert status==200,data
    with patch.object(main.AuthService,'user_from_request',side_effect=HTTPException(403,'Account sospeso.')):
        # Call outside request helper because it supplies its own auth stub.
        from fastapi.testclient import TestClient
        with patch.object(main.AnalyticsService,'record'):
            assert TestClient(main.app).get(url).status_code==403


def test_dismissals_include_both_direct_red_and_second_yellow():
    rows=[{'external_player_id':1,'payload':{'player':{'name':'A'},'statistics':{'cards':{'red':1,'yellowred':2}}}}]
    player=season_players(rows)[0]
    assert player['red_direct']==1 and player['yellow_red']==2 and player['red']==3


def test_partial_club_spells_do_not_turn_unknown_statistics_into_totals():
    base={'external_player_id':1,'payload':{'player':{'name':'A'},'statistics':{'goals':{'total':2,'assists':1}}}}
    unknown={'external_player_id':1,'payload':{'player':{'name':'A'},'statistics':{'goals':{'total':None,'assists':2}}}}
    player=season_players([base,unknown])[0]
    assert player['goals'] is None and player['assists']==3 and player['contributions'] is None

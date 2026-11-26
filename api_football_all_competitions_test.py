from unittest.mock import Mock
import pytest
from app.services.api_football_all_competitions_service import ApiFootballAllCompetitionsService as AllCompetitions
from app.services.api_football_dataset_store import ApiFootballDatasetStore
from app.services.api_football_bulk_service import ApiFootballBulkService


def fixture(day='2026-07-02T18:00:00Z', league=667, year=2026, home=1, away=2):
    return {'fixture':{'id':90,'date':day},'league':{'id':league,'season':year},'teams':{'home':{'id':home},'away':{'id':away}}}


@pytest.mark.parametrize('day,league,year,home,expected',[
    ('2026-07-01T00:00:00Z',667,2026,1,True),
    ('2027-01-02T18:00:00Z',667,2027,1,True),
    ('2026-11-01T18:00:00Z',2,2026,1,True),
    ('2026-06-30T23:59:00Z',667,2026,1,False),
    ('2027-07-01T00:00:00Z',667,2027,1,False),
    ('2026-11-01T18:00:00Z',2,2026,7,False),
])
def test_import_scope_uses_football_dates_and_at_least_one_target_club(day,league,year,home,expected):
    assert AllCompetitions.in_scope(fixture(day,league,year,home),'2026-2027',{1}) is expected


def test_archive_uses_actual_competition_id():
    store=object.__new__(ApiFootballDatasetStore);store.teams={};store.players={};store.matches={}
    assert store.record('2026-2027','fixture',90,fixture(),'key',league=667)['league']==667
    assert store.record('2026-2027','player_profile',8,{},'key')['league']==135


def test_default_league_import_still_rejects_foreign_competition():
    service=ApiFootballBulkService(client=Mock(),store=Mock(),progress=lambda _:None)
    service.fetch=lambda *args:([fixture(league=2)],'key')
    with pytest.raises(ValueError,match='non coerente'):service.fixture_details('2026-2027',[90])
    service.importer=Mock()
    with pytest.raises(ValueError,match='non coerente'):
        service.fixture_details('2026-2027',[90],validate_fixture=lambda row:False)
    service.importer.collect_event.assert_not_called()


def test_expected_coverage_gaps_are_preserved_without_hiding_real_errors():
    from unittest.mock import MagicMock
    service=AllCompetitions(client=Mock(),store=MagicMock(),progress=lambda _:None)
    warning={'section':'fixture_details:9','message':'Presenze o formazioni parziali.'}
    failure={'section':'extra_fixture_details:1','message':'Risposta dettagli partita incompleta'}
    result=service.finalize_coverage({'id':'test','status':'partial','errors':[warning]})
    assert result['status']=='completed' and result['coverage_gaps']==[warning] and not result['errors']
    result=service.finalize_coverage({'id':'test','status':'partial','errors':[warning,failure]})
    assert result['status']=='partial' and result['errors']==[failure]
    result=service.finalize_coverage({'id':'test','status':'quota_paused','errors':[warning]})
    assert result['status']=='quota_paused'


def test_friendlies_clubs_plural_is_classified_as_friendly():
    from app.services.api_football_import_service import ApiFootballImportService
    from types import SimpleNamespace
    row=SimpleNamespace(status='scheduled',home_score=None,away_score=None,is_friendly=False)
    ApiFootballImportService._update_match(row,{'status':{'type':'finished'},'tournament':{'name':'Friendlies Clubs'}})
    assert row.is_friendly and row.competition_type=='friendly'


def test_ferencvaros_fixture_aliases_choose_one_complete_api_record():
    from app.services.team_match_service import TeamMatchService
    direct={'match_id':4720,'date':'05.11.26','home_team':'Milan','away_team':'Ferencvaros','players':16,'players_with_advanced_stats':0,'source':'diretta','score':'0-2'}
    api={**direct,'match_id':5288,'home_team':'AC Milan','away_team':'Ferencvarosi TC','players':31,'players_with_advanced_stats':44,'source':'api_football'}
    assert TeamMatchService._deduplicate([direct,api])==[api]
    assert TeamMatchService._same_fixture_teams('Milan','Ferencvaros','AC Milan','Ferencvarosi TC')

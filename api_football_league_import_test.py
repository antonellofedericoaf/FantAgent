from datetime import datetime, timezone
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.api_football_league_import_service import ApiFootballLeagueImportService


class TeamsClient:
    def get(self, endpoint, **params):
        assert endpoint=='teams' and params=={'league':135,'season':2026}
        return [{'team':{'id':489,'name':'AC Milan'}},{'team':{'id':517,'name':'Venezia'}}]


def event(event_id, kickoff, status='finished'):
    return {'id':event_id,'startTimestamp':int(kickoff.replace(tzinfo=timezone.utc).timestamp()),
            'status':{'type':status},'homeTeam':{'slug':'home'},'awayTeam':{'slug':'away'}}


def test_resolver_uses_provider_ids_for_selected_season():
    teams=ApiFootballTeamResolver(TeamsClient()).league('Serie A','2026-2027',remote=True)
    assert [(t.name,t.team_id) for t in teams]==[('Milan',489),('Venezia',517)]


def test_delta_filters_known_and_scheduled_events():
    events=[event(1,datetime(2026,7,10)),event(2,datetime(2026,7,20)),event(3,datetime(2026,7,25),'scheduled')]
    options={'events':events,'season':'2026-2027','since_date':datetime(2026,7,15).date(),'known_ids':{'2'}}
    assert ApiFootballLeagueImportService._select_events(**options,full=False)==[]
    assert [r['id'] for r in ApiFootballLeagueImportService._select_events(**options,full=True)]==[2]
    assert ApiFootballLeagueImportService._parse_since('2026-07-20')==datetime(2026,7,20).date()
    assert ApiFootballLeagueImportService._event_url(events[0])=='https://v3.football.api-sports.io/fixtures?id=1'

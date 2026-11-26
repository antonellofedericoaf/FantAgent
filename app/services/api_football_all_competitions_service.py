"""Import every covered club fixture of the season's Serie A teams, without duplicates."""
from collections import Counter
import json
from sqlalchemy import text
from datetime import datetime, timezone, timedelta
from app.collectors.api_football.collector import ApiFootballCollector
from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.api_football_bulk_service import ApiFootballBulkService, BulkSectionError


class ApiFootballAllCompetitionsService(ApiFootballBulkService):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Opponents can add thousands of identities: import their match data first.
        self.importer.enrich_new_profiles = False

    def run(self, seasons, profiles_only=False):
        result=super().run(seasons,profiles_only=profiles_only)
        return self.finalize_coverage(result)

    def finalize_coverage(self, result):
        warnings=[];errors=[]
        for error in result['errors']:
            expected=error['section'].startswith('fixture_details:') and error['message'] in {
                'Presenze o formazioni parziali.',
                'Formazioni non disponibili; risposta conservata per verifica.'}
            (warnings if expected else errors).append(error)
        result['coverage_gaps']=warnings
        result['errors']=errors
        if result['status']=='partial' and not errors:
            result['status']='completed'
        with self.store.engine.begin() as c:
            c.execute(text("""UPDATE api_football_bulk_runs SET status=:status,
                summary=summary||CAST(:coverage AS JSONB),updated_at=NOW()
                WHERE id=:id"""),{'id':result['id'],'status':result['status'],
                'coverage':json.dumps({'errors':errors,'coverage_gaps':warnings,'mode':'all_competitions'})})
        return result

    @staticmethod
    def in_scope(row, season, team_ids):
        year = ApiFootballTeamResolver.season_year(season)
        try:
            stamp = datetime.fromisoformat(row['fixture']['date'].replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            clubs = {row['teams'][side]['id'] for side in ('home', 'away')}
            return bool(clubs & set(team_ids)) and datetime(year, 7, 1, tzinfo=timezone.utc) <= stamp < datetime(year+1, 7, 1, tzinfo=timezone.utc)
        except (KeyError, TypeError, ValueError):
            return False

    def season(self, season):
        self.mode = 'all_competitions'
        self._run_update(self.requested_seasons, 'running')
        year = ApiFootballTeamResolver.season_year(season)
        teams, _ = self.fetch('teams', {'league':135, 'season':year})
        team_ids = {row['team']['id'] for row in teams}
        if len(team_ids) != 20:
            raise BulkSectionError('Elenco delle squadre Serie A incompleto; nessun import esteso avviato.')
        fixtures = {}
        for team in sorted(team_ids):
            # Calendar-year competitions (friendlies) can cross the football-season boundary.
            years = range(year, min(year+1, datetime.now(timezone.utc).year)+1)
            for api_year in years:
                rows, key = self.fetch('fixtures', {'team':team, 'season':api_year})
                for row in rows:
                    if not self.in_scope(row, season, team_ids):
                        continue
                    fixtures[row['fixture']['id']] = row
                    if row['league']['id'] != 135:
                        self.store.put([self.store.record(season,'fixture',row['fixture']['id'],row,key,
                            fixture=row['fixture']['id'],league=row['league']['id'])])
            self.emit(section='team_calendar',team=team,fixtures=len(fixtures),status='complete')
        extra = [row for row in fixtures.values() if row['league']['id'] != 135]
        for row in extra:
            self.importer.store_fixture(ApiFootballCollector.event(row))
        finished = sorted([row for row in extra if row['fixture']['status']['short'] in {'FT','AET','PEN'}],
                          key=lambda row:row['fixture']['date'])
        self.player_ids = set()
        self.recent_fixture_ids = {row['fixture']['id'] for row in finished if datetime.fromisoformat(row['fixture']['date'].replace('Z','+00:00')) >= datetime.now(timezone.utc)-timedelta(days=7)}
        self.emit(section='all_competitions_calendar',fixtures=len(extra),completed=len(finished),
                  competitions=dict(Counter(row['league']['name'] for row in extra)),status='complete')
        for index in range(0, len(finished), 20):
            ids = [row['fixture']['id'] for row in finished[index:index+20]]
            self.stage(season,'extra_fixture_details:'+str(index//20+1),
                lambda ids=ids:self.fixture_details(season,ids,validate_fixture=lambda row:self.in_scope(row,season,team_ids)))
            self._run_update(self.requested_seasons, 'running')
        self.store.reload_links()
        for row in finished:
            fixture = row['fixture']['id']
            def periods(row=row, fixture=fixture):
                response,key=self.fetch('fixtures/statistics',{'fixture':fixture,'half':'true'})
                records=[self.store.record(season,'fixture_period_statistics',str(fixture)+':'+str(item['team']['id']),
                    item,key,team=item['team']['id'],fixture=fixture,league=row['league']['id']) for item in response]
                return self.store.put(records,request_scope=(season,key))
            self.stage(season,'extra_period_statistics:'+str(fixture),periods)
        self.store.reload_links()
        self.emit(section='all_competitions',status='complete',fixtures=len(extra),finished=len(finished))

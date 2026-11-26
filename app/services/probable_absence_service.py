from copy import deepcopy
from sqlalchemy import text
from app.database.connection import engine
from app.normalization.team_names import canonical_team_name
from app.services.form_availability_service import FormAvailabilityService
from app.normalization.season import football_season_from_date
from datetime import date


class ProbableAbsenceService:
    @staticmethod
    def attach(payload):
        result=deepcopy(payload)
        names={canonical_team_name(team['team']) for fixture in result.get('fixtures',[]) for team in fixture.get('teams',[])}
        if not names:return result
        with engine.connect() as c:
            players=[dict(row) for row in c.execute(text("""SELECT p.id,p.name,t.name AS team FROM players p
                LEFT JOIN player_serie_a_status s ON s.player_id=p.id AND s.season=:season
                JOIN teams t ON t.id=COALESCE(s.team_id,p.team_id)
                WHERE p.status='ACTIVE' AND s.eligible IS DISTINCT FROM FALSE"""),{'season':football_season_from_date(date.today())}).mappings()
                if canonical_team_name(row['team']) in names]
        availability=FormAvailabilityService().load([p['id'] for p in players])
        for fixture in result.get('fixtures',[]):
            for team in fixture.get('teams',[]):
                team['injuries']=[]
                for player in players:
                    value=availability.get(player['id'],{})
                    if canonical_team_name(player['team'])!=canonical_team_name(team['team']) or value.get('availability_status') not in {'unavailable','review'}:continue
                    team['injuries'].append({'player_id':player['id'],'player':player['name'],
                        'reason':value['availability_reason'],'status':value['availability_status'],
                        'return_date':value.get('availability_return_date'),
                        'return_label':'Recupero da definire' if not value.get('availability_return_date') else 'Rientro indicativo: '+value['availability_return_date'],
                        'checked_at':value['availability_checked_at']})
                team['injuries'].sort(key=lambda row:row['player'])
        return result

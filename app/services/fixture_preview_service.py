"""Read-only fixture comparison using local, season-scoped archives."""
from datetime import datetime
from sqlalchemy import text
from app.database.connection import engine
from app.normalization.team_names import canonical_team_name,same_team
from app.services.statistics_cache_service import StatisticsCacheService


class FixturePreviewService:
    @staticmethod
    def seasons(season):
        def load():
            with engine.connect() as c:
                rows=c.execute(text("""SELECT kind,payload,external_team_id,imported_at FROM api_football_datasets
                    WHERE season=:season AND league_id=135 AND kind IN ('team_season','standing')
                    ORDER BY imported_at DESC,id DESC"""),{'season':season}).mappings().all()
            teams={}
            for row in rows:
                payload=row['payload'];name=(payload.get('team') or {}).get('name')
                if not name:continue
                key=canonical_team_name(name).casefold();item=teams.setdefault(key,{'team':name})
                kind='statistics' if row['kind']=='team_season' else 'standing'
                if kind not in item:item[kind]=payload;item[kind+'_updated_at']=str(row['imported_at'])
            return teams
        return StatisticsCacheService.get('comparison',{'season':season},load)

    @classmethod
    def build(cls,fixture,allowed_lineups):
        season=fixture['season'];teams=cls.seasons(season)
        def day(value):
            try:return datetime.fromisoformat(value.replace('Z','+00:00')).date()
            except (AttributeError,ValueError):return None
        upcoming_day=day(fixture.get('kickoff_at'))
        probable=next((f for f in allowed_lineups.get('fixtures',[]) if
            f.get('season')==season and same_team(f.get('home_team'),fixture['home_team']) and
            same_team(f.get('away_team'),fixture['away_team']) and
            (upcoming_day is None or day(f.get('kickoff_at')) is None or day(f.get('kickoff_at'))==upcoming_day) and
            (fixture['match_id'] in [f.get('match_id'),*(f.get('match_ids') or [])] or
             upcoming_day is not None and day(f.get('kickoff_at'))==upcoming_day)),None)
        if probable:
            probable={**probable,'teams':[{**t,'team':next((fixture[s] for s in ('home_team','away_team') if same_team(t.get('team'),fixture[s])),t.get('team'))} for t in probable.get('teams',[])]}
        return {'fixture':fixture,'teams':[teams.get(canonical_team_name(fixture[s]).casefold(),{'team':fixture[s]})
                for s in ('home_team','away_team')],
            'probable':probable,'lineups_generated_at':allowed_lineups.get('generated_at'),
            'lineups_warning':allowed_lineups.get('warning'),'entitlement':allowed_lineups.get('entitlement')}

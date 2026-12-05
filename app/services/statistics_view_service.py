"""One cached dataset per filter set; ordering and paging do not rerun queries."""
from app.services.statistics_cache_service import StatisticsCacheService
from app.services.player_form_service import PlayerFormService
from app.services.api_football_stats_service import ApiFootballStatsService


class StatisticsViewService:
    @staticmethod
    def advanced(season,team=None,aggregate=False,competition=None,friendlies_only=False,official_only=False):
        params=dict(season=season,competition=competition,friendlies_only=friendlies_only,official_only=official_only)
        def load():
            if team:
                service=ApiFootballStatsService();kwargs={**params,'team_name':team,'sort_by':'rating' if aggregate else 'date','order':'desc'}
                if not aggregate:kwargs['limit']=1000000
                return getattr(service,'aggregate' if aggregate else 'list')(**kwargs)
            return getattr(PlayerFormService(),'league_aggregate' if aggregate else 'league_stats')(
                **params,sort_by='rating' if aggregate else 'date',order='desc',**({} if aggregate else {'limit':1000000}))
        return StatisticsCacheService.get('aggregate' if aggregate else 'advanced',{**params,'team':team},load)

    @staticmethod
    def select(rows,player_name=None,sort_by='rating',order='desc',limit=None):
        ApiFootballStatsService._validate_sort(sort_by,order)
        if player_name:
            from app.normalization.player_names import name_tokens
            needle=' '.join(name_tokens(player_name))
            rows=[r for r in rows if needle in ' '.join(name_tokens(r.get('player','')))]
        rows=ApiFootballStatsService._sort(rows,sort_by=sort_by,order=order)
        return rows[:limit] if limit else rows

    @staticmethod
    def summary(parameters):
        from app.services.dashboard_service import DashboardService
        defaults=dict(league='Serie A',season=None,player_name=None,friendlies_only=False,
            official_only=False,competition=None,scope='club',from_date=None,to_date=None,
            sort_by='minutes',position=None)
        parameters={**defaults,**parameters,'sort_by':'minutes'}
        return StatisticsCacheService.get('summary-v2-lineup-identities',parameters,
            lambda:DashboardService.league_summary(**parameters))

    @classmethod
    def warm(cls,season):
        cls.summary({'season':season})
        cls.advanced(season,aggregate=False)
        cls.advanced(season,aggregate=True)
        return {'season':season,'statistics':'ready'}

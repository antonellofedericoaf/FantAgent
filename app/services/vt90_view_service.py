"""Shared filtering, aggregation and exports for the Tattica90 vote catalogue."""
from app.services.vt90_service import Vt90Service
from app.services.derived_result_service import DerivedResultService
from app.services.result_page_service import result_page, sort_rows
from app.normalization.season import football_season_date_range
from app.normalization.team_names import same_team


class Vt90ViewService:
    SORT_FIELDS={'player','team','vt90','vt90_calibrated','fvt90','fvt90_calibrated','minutes','coverage','matches'}
    def __init__(self,store=None):self.store=store or Vt90Service()

    def available(self,season):
        football_season_date_range(season)
        records=self.store.records(season)
        if not records and not self.store.has_source_data(season):return []
        if not records:
            DerivedResultService.get_or_compute('vt90-ratings',{'season':season},lambda:self.store.recompute(season),read_only=True)
        return [r for r in records if r.get('team') or r.get('played') or r.get('minutes') is not None or r.get('vt90') is not None]

    def catalogue(self,season):
        rows=self.available(season)
        rounds=sorted({r['round'] for r in rows if r.get('round') is not None})
        return {'season':season,'rounds':rounds,'latest_round':max(rounds) if rounds else None,
            'teams':sorted({r['team'] for r in rows if r.get('team')}),'model':self.store.metadata(),
            'appearances':len(rows),'rated':sum(r['vt90'] is not None for r in rows)}

    def select(self,season,mode='season',round_number=None,team=None,player=None,role=None):
        if mode not in {'season','matches'}:raise ValueError('Vista VT90 non valida.')
        if round_number is not None and not 1<=round_number<=38:raise ValueError('Giornata non valida.')
        rows=self.available(season)
        rows=[r for r in rows if (mode=='season' or round_number is None or r.get('round')==round_number)
            and (not team or same_team(r.get('team'),team))
            and (not player or player.casefold() in r['player'].casefold())
            and (not role or r['position']==role)]
        return self.store.aggregate(rows) if mode=='season' else rows

    def page(self,season,mode='season',round_number=None,team=None,player=None,role=None,page=1,page_size=40,sort_by='vt90',order='desc'):
        if sort_by not in self.SORT_FIELDS or order not in {'asc','desc'}:raise ValueError('Ordinamento VT90 non valido.')
        rows=self.select(season,mode,round_number,team,player,role)
        result=result_page(sort_rows(rows,[{'field':sort_by,'order':order}]),page,page_size)
        result.update(model=self.store.metadata(),mode=mode,round=round_number,
            rated=sum(r['vt90'] is not None for r in rows),export_linked=sum(r.get('listone_id') is not None for r in rows))
        return result

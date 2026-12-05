"""Shared filtering, aggregation and exports for the Tattica90 vote catalogue."""
from app.services.vt90_service import Vt90Service
from app.services.vt90_policy import single_rating
from app.services.derived_result_service import DerivedResultService
from app.services.result_page_service import result_page, sort_rows
from app.normalization.season import football_season_date_range
from app.normalization.team_names import same_team
from app.normalization.player_names import name_tokens


class Vt90ViewService:
    SORT_FIELDS={'player','team','vt90','vt90_calibrated','fvt90','fvt90_calibrated','minutes','coverage','matches'}
    def __init__(self,store=None,*,allow_stale=False,official_only=False):
        self.store=store or Vt90Service()
        self.allow_stale=allow_stale
        self.official_only=official_only
        self.snapshot={"status":"ready","is_stale":False}

    def available(self,season):
        football_season_date_range(season)
        if self.official_only:
            from app.services.vt90_official_records import official_records
            records=official_records(season,self.store.engine)
            self.snapshot={"status":"published" if records else "waiting_validation","is_stale":False,
                "message":"Sono visibili solo i voti pubblicati dopo la validazione post-gara."}
            return records
        records=self.store.records(season,allow_stale=True) if self.allow_stale else self.store.records(season)
        if self.allow_stale and records:
            self.snapshot=self.store.archive_status(season,records)
        if not records and not self.store.has_source_data(season):return []
        if not records:
            DerivedResultService.get_or_compute('vt90-ratings',{'season':season},lambda:self.store.recompute(season),read_only=True)
            if self.allow_stale:
                records=self.store.records(season,allow_stale=True)
                if records:
                    self.snapshot=self.store.archive_status(season,records)
                else:
                    from app.services.derived_result_service import SnapshotPending
                    raise SnapshotPending('Preparazione dei voti in corso. Riprova fra qualche secondo.')
        return [single_rating(r) for r in records if r.get('team') or r.get('played') or r.get('minutes') is not None or r.get('vt90') is not None]

    def catalogue(self,season):
        rows=self.available(season)
        rounds=sorted({r['round'] for r in rows if r.get('round') is not None})
        return {'season':season,'rounds':rounds,'latest_round':max(rounds) if rounds else None,
            'teams':sorted({r['team'] for r in rows if r.get('team')}),'model':self.store.metadata(),
            'appearances':len(rows),'rated':sum(r['vt90'] is not None for r in rows),'snapshot':self.snapshot}

    def select(self,season,mode='season',round_number=None,team=None,player=None,role=None):
        if mode not in {'season','matches'}:raise ValueError('Vista VT90 non valida.')
        if round_number is not None and not 1<=round_number<=38:raise ValueError('Giornata non valida.')
        rows=self.available(season)
        rows=[r for r in rows if (mode=='season' or round_number is None or r.get('round')==round_number)
            and (not team or same_team(r.get('team'),team))
            and (not player or ' '.join(name_tokens(player)) in ' '.join(name_tokens(r['player'])))
            and (not role or r['position']==role)]
        return self.store.aggregate(rows) if mode=='season' else rows

    def page(self,season,mode='season',round_number=None,team=None,player=None,role=None,page=1,page_size=40,sort_by='vt90',order='desc'):
        sort_by={'vt90_calibrated':'vt90','fvt90_calibrated':'fvt90'}.get(sort_by,sort_by)
        if sort_by not in self.SORT_FIELDS or order not in {'asc','desc'}:raise ValueError('Ordinamento VT90 non valido.')
        rows=self.select(season,mode,round_number,team,player,role)
        result=result_page(sort_rows(rows,[{'field':sort_by,'order':order}]),page,page_size)
        result.update(model=self.store.metadata(),mode=mode,round=round_number,
            snapshot=self.snapshot,rated=sum(r['vt90'] is not None for r in rows),export_linked=sum(r.get('listone_id') is not None for r in rows))
        return result

"""Incremental starting scores and global role assignment (project model v1)."""
from dataclasses import dataclass, field, asdict
from typing import Literal
import math
from scipy.optimize import linear_sum_assignment

Status=Literal['TITOLARE','PANCHINA','INFORTUNATO','SQUALIFICATO']


@dataclass(frozen=True)
class MatchHistory:
    id_partita:int
    stato:Status
    minuti_giocati:int=0


@dataclass
class SquadPlayer:
    id:int
    nome:str
    ruolo_primario:str
    ruoli_secondari:list[str]=field(default_factory=list)
    disponibile_prossima:bool=True
    prior_score:float=50.0
    storico_partite:list[MatchHistory]=field(default_factory=list)


def clamp(value,low=0.0,high=100.0):
    value=float(value)
    return max(low,min(high,value)) if math.isfinite(value) else low


def score_player(player:SquadPlayer):
    active=[r for r in player.storico_partite if r.stato not in {'INFORTUNATO','SQUALIFICATO'}]
    stop=0
    for row in player.storico_partite:
        if row.stato=='INFORTUNATO':stop+=1
        elif row.stato=='SQUALIFICATO':continue
        else:break
    recovery=.85 if stop>=3 else 1.0
    g=len(active);long=active[:10];short=active[:4]
    def proportions(rows):
        n=len(rows)
        if not n:return 0.0,0.0,0.0
        return (sum(r.stato=='TITOLARE' for r in rows)/n,
                sum(clamp(r.minuti_giocati,0,90) for r in rows)/(n*90),
                sum(r.stato=='PANCHINA' and r.minuti_giocati>=20 for r in rows)/n)
    starts,minutes,subs=proportions(long);short_starts,short_minutes,_=proportions(short)
    hierarchy=100*(.45*starts+.35*minutes+.20*subs)
    recent=100*(.65*short_starts+.35*short_minutes)
    calculated=.55*hierarchy+.45*recent
    prior=clamp(player.prior_score)
    raw=prior if g==0 else (g*calculated+(4-g)*prior)/4 if g<4 else calculated
    return {'player_id':player.id,'score_raw':raw,'score_base':raw*recovery,'score_calculated':calculated,
            'hierarchy_score':hierarchy,'recent_score':recent,'eligible_games':g,
            'long_window':len(long),'short_window':len(short),'medical_stop':stop,
            'return_multiplier':recovery,'emergency_multiplier':1.0,
            'starter_rate_long':starts,'minute_share_long':minutes,'sub_rate_long':subs}


def compute_scores(players:list[SquadPlayer], score_mode='combined'):
    if score_mode not in {'combined','recent'}:raise ValueError('Modello di titolarità non valido.')
    eligible=[p for p in players if p.disponibile_prossima]
    base={p.id:score_player(p) for p in eligible}
    # Evaluate all substitutes against the same unpenalized base scores.
    for player in eligible:
        score=base[player.id]
        active=[r for r in player.storico_partite if r.stato not in {'INFORTUNATO','SQUALIFICATO'}]
        baseline=active[3:10]
        if len(active)<4 or not baseline:continue
        historic=sum(r.stato=='TITOLARE' for r in baseline)/len(baseline)
        if historic>=.30:continue
        recent_starts=[]
        for row in active[:3]:
            if row.stato!='TITOLARE':break
            recent_starts.append(row.id_partita)
        if not recent_starts:continue
        for teammate in eligible:
            if teammate.id==player.id or teammate.ruolo_primario!=player.ruolo_primario or base[teammate.id]['score_raw']*base[teammate.id]['return_multiplier']<=65:continue
            history={r.id_partita:r.stato for r in teammate.storico_partite}
            if any(history.get(mid) in {'INFORTUNATO','SQUALIFICATO'} for mid in recent_starts):
                score['emergency_multiplier']=.75
                score['score_base']=score['score_raw']*score['return_multiplier']*.75
                score['returning_starter_id']=teammate.id
                break
    if score_mode=='recent':
        # Keep the hierarchy-based emergency-substitute check shared between
        # views; only the performance window changes for the recent board.
        for player in eligible:
            score=base[player.id];g=score['eligible_games'];prior=clamp(player.prior_score)
            raw=prior if g==0 else (g*score['recent_score']+(4-g)*prior)/4 if g<4 else score['recent_score']
            score['score_raw']=raw
            score['score_calculated']=score['recent_score']
            score['score_base']=raw*score['return_multiplier']*score['emergency_multiplier']
    for score in base.values():score['score_mode']=score_mode
    return base


def optimize_lineup(players:list[SquadPlayer],recent_formations:list[str],formation_slots:dict[str,list[str]], *, score_mode='combined'):
    eligible=sorted([p for p in players if p.disponibile_prossima],key=lambda p:p.id)
    scores=compute_scores(eligible,score_mode=score_mode)
    shapes=list(dict.fromkeys(recent_formations[:5]))
    shapes=[shape for shape in shapes if len(formation_slots.get(shape,[]))==11]
    if not shapes:return {'formation':None,'assignments':[],'scores':scores,'alternatives':[],'reason':'no_observed_formation'}
    candidates=[]
    for shape in shapes:
        slots=formation_slots[shape]
        matrix=[[scores[p.id]['score_base']*(1.0 if slot==p.ruolo_primario else .85 if slot in p.ruoli_secondari else .1) for slot in slots] for p in eligible]
        if not eligible:
            candidates.append({'formation':shape,'assignments':[],'total_score':0.,'objective':0.,'continuity_multiplier':1.02 if shape==recent_formations[0] else 1.0});continue
        rows,cols=linear_sum_assignment(matrix,maximize=True)
        # Resolve numerical ties by role fit while keeping the exact original
        # maximum. The published objective never includes a tie-break bonus.
        fit_matrix=[[1.0 if slot==p.ruolo_primario else .85 if slot in p.ruoli_secondari else .1 for slot in slots] for p in eligible]
        tie_matrix=[[value+1e-9*fit_matrix[i][j] for j,value in enumerate(row)] for i,row in enumerate(matrix)]
        tie_rows,tie_cols=linear_sum_assignment(tie_matrix,maximize=True)
        optimum=sum(matrix[int(i)][int(j)] for i,j in zip(rows,cols))
        alternative=sum(matrix[int(i)][int(j)] for i,j in zip(tie_rows,tie_cols))
        if abs(optimum-alternative)<1e-10:rows,cols=tie_rows,tie_cols
        assignments=[]
        for i,j in zip(rows,cols):
            player=eligible[int(i)];slot=slots[int(j)]
            fit=1.0 if slot==player.ruolo_primario else .85 if slot in player.ruoli_secondari else .1
            assignments.append({'player_id':player.id,'slot':slot,'slot_index':int(j),'fit':fit,'slot_score':matrix[int(i)][int(j)],'score':scores[player.id]['score_base']})
        total=sum(r['slot_score'] for r in assignments);continuity=1.02 if shape==recent_formations[0] else 1.0
        candidates.append({'formation':shape,'assignments':sorted(assignments,key=lambda r:r['slot_index']),
            'total_score':total,'objective':total*continuity,'continuity_multiplier':continuity})
    best=max(candidates,key=lambda r:(len(r['assignments']),r['objective']))
    return {**best,'scores':scores,'alternatives':[{k:v for k,v in r.items() if k!='assignments'} for r in candidates],
            'reason':'scipy_global_assignment','model_version':'api_lineup_v2_incremental_two_views','score_mode':score_mode}

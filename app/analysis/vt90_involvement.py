"""Frozen role references and bounded involvement, with no I/O beyond the bundled reference."""
from functools import lru_cache
import json
from math import copysign,isfinite
from pathlib import Path

REFERENCE_VERSION = 'vt90-ref-g12-2026-2027-v1'
PHYSICAL = ('kilometersCovered','numberOfSprints','metersCoveredRunningKm',
            'metersCoveredHighSpeedRunningKm','metersCoveredSprintingKm')
METRICS = ('totalProgression','totalOwnHalfPasses','accurateOwnHalfPasses',
           'totalOppositionHalfPasses','accurateOppositionHalfPasses',*PHYSICAL)
BROAD = {'D':'Difensori','M':'Centrocampisti','F':'Attaccanti'}
ROLE_GROUPS = {
    'centre_back':'Centrali','left_back':'Terzini e quinti','right_back':'Terzini e quinti',
    'left_wing_back':'Terzini e quinti','right_wing_back':'Terzini e quinti',
    'central_midfield':'Centrocampisti centrali','defensive_midfield':'Mediani',
    'attacking_midfield':'Trequartisti','left_winger':'Ali','right_winger':'Ali',
    'left_midfield':'Ali','right_midfield':'Ali','centre_forward':'Punte',
}


def valid_number(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)):
        return None
    return float(value) if isfinite(value) and 0<=value<=100000 else None


@lru_cache(maxsize=1)
def references():
    data=json.loads(Path(__file__).with_name('vt90_reference_v1.json').read_text())
    if data['version']!=REFERENCE_VERSION:
        raise ValueError('Versione dei riferimenti VT90 incoerente.')
    return data


def make_input(record,role_group=None):
    if not record:
        return None
    return {
        'reference_version':REFERENCE_VERSION,
        'source_minutes':record.get('minutes'),
        'source_position':record.get('source_position'),
        'role_group':role_group,
        'metrics':{key:record.get('metrics',{}).get(key) for key in METRICS},
    }


def involvement(data):
    raw=data.coinvolgimento
    info={'reference_version':REFERENCE_VERSION,'cap':.40,'components':{},'references':{},
          'total':None,'provisional_references':True}
    if not isinstance(raw,dict) or data.ruolo=='PORTIERE':
        info['reason']='portiere_o_dati_assenti'
        return None,info
    if raw.get('reference_version')!=REFERENCE_VERSION:
        info['reason']='riferimento_non_disponibile'
        return None,info
    minutes=valid_number(raw.get('source_minutes'))
    api_minutes=valid_number(data.minuti_giocati)
    if minutes is None or api_minutes is None or minutes>120 or api_minutes>120 or min(minutes,api_minutes)<30 or abs(minutes-api_minutes)>5:
        info['reason']='minuti_insufficienti_o_incoerenti'
        return None,info
    broad=BROAD.get(raw.get('source_position'))
    if broad is None:
        info['reason']='ruolo_non_disponibile'
        return None,info
    metric_input=raw.get('metrics')
    if not isinstance(metric_input,dict):
        info['reason']='metriche_non_disponibili'
        return None,info
    metrics={key:valid_number(metric_input.get(key)) for key in METRICS}
    group=raw.get('role_group')
    candidates=list(dict.fromkeys([group,broad])) if group in ROLE_GROUPS.values() else [broad]
    ref=references()
    info.update(role_group=group,broad_role=broad,source_minutes=minutes,metrics=metrics)
    available=False

    def score(key):
        nonlocal available
        value=metrics.get(key)
        if value is None:
            return None
        for candidate in candidates:
            center=ref['groups'].get(candidate,{}).get(key)
            if center is None or center<=0:
                continue
            z=(value*90/minutes)/center-1
            result=copysign(min(1.,max(0.,abs(z)-.20)/.80),z) if abs(z)>.2 else 0.
            info['references'][key]={'group':candidate,'center_per90':center,'observed_per90':value*90/minutes}
            available=True
            return result
        return None

    carry=score('totalProgression')
    components={'progressione':.25*carry if carry is not None else 0.}
    own,opp,accurate_own,accurate_opp=(metrics[k] for k in (
        'totalOwnHalfPasses','totalOppositionHalfPasses','accurateOwnHalfPasses','accurateOppositionHalfPasses'))
    allowed=False
    if all(v is not None for v in (own,opp,accurate_own,accurate_opp)) and accurate_own<=own and accurate_opp<=opp and own+opp>=15:
        accuracy=100*(accurate_own+accurate_opp)/(own+opp)
        info['passing_accuracy']=accuracy
        for candidate in candidates:
            if candidate in ref['accuracy']:
                threshold=ref['accuracy'][candidate]-5
                info.update(passing_threshold=threshold,passing_reference_group=candidate)
                allowed=accuracy>=threshold
                break
    info['passing_bonus_allowed']=allowed
    passing=0.
    for key,cap in [('totalOwnHalfPasses',.05),('totalOppositionHalfPasses',.15)]:
        value=score(key)
        if value is not None:
            contribution=cap*value
            passing+=contribution if contribution<=0 or allowed else 0.
    components['passaggi']=passing
    nonphysical_available=available
    physical=[score(key) for key in PHYSICAL]
    known=[value for value in physical if value is not None]
    components['fisico']=.05*max(0.,sum(known)/len(known)) if len(known)>=3 else 0.
    if len(known)<3:
        available=nonphysical_available
    # The physical block requires three metrics; fewer do not constitute an observed term.
    if not available:
        info['reason']='riferimenti_o_metriche_insufficienti'
        return None,info
    total=max(-.40,min(.40,sum(components.values())))
    info.update(components=components,total_before_cap=sum(components.values()),total=total)
    return total,info

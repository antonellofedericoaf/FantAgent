"""Optional, bounded replacements for VT90 field components; no I/O."""
from dataclasses import dataclass,fields,asdict
from math import isfinite
from collections.abc import Mapping


@dataclass(frozen=True)
class StatisticheSofaScore:
    xg:float|None=None
    xgot:float|None=None
    pali_traverse:int|None=None
    tiri_murati:int|None=None
    xa:float|None=None
    grandi_occasioni_create:int|None=None
    cross_precisi:int|None=None
    lanci_lunghi_precisi:int|None=None
    passaggi_meta_avversaria:int|None=None
    precisi_meta_avversaria:int|None=None
    palloni_recuperati:int|None=None
    possessi_persi:int|None=None
    controlli_sbagliati:int|None=None
    conduzioni_progressive:int|None=None
    distanza_conduzioni_prog:float|None=None
    spazzate_respinte:int|None=None
    contrasti_ultimo_uomo:int|None=None
    duelli_vinti:int|None=None
    duelli_persi:int|None=None
    duelli_aerei_vinti:int|None=None
    duelli_aerei_persi:int|None=None
    distanza_km:float|None=None
    velocita_max:float|None=None
    sprint:int|None=None


SOURCE_MAP={'xg':'expectedGoals','xgot':'expectedGoalsOnTarget','pali_traverse':'hitWoodwork','tiri_murati':'blockedScoringAttempt',
    'xa':'expectedAssists','grandi_occasioni_create':'bigChanceCreated','cross_precisi':'accurateCross','lanci_lunghi_precisi':'accurateLongBalls',
    'passaggi_meta_avversaria':'totalOppositionHalfPasses','precisi_meta_avversaria':'accurateOppositionHalfPasses',
    'palloni_recuperati':'ballRecovery','possessi_persi':'possessionLostCtrl','controlli_sbagliati':'unsuccessfulTouch',
    'conduzioni_progressive':'progressiveBallCarriesCount','distanza_conduzioni_prog':'totalProgressiveBallCarriesDistance',
    'spazzate_respinte':'totalClearance','contrasti_ultimo_uomo':'lastManTackle','duelli_vinti':'duelWon','duelli_persi':'duelLost',
    'duelli_aerei_vinti':'aerialWon','duelli_aerei_persi':'aerialLost','distanza_km':'kilometersCovered','velocita_max':'topSpeed','sprint':'numberOfSprints'}


def number(value):
    if value is None or isinstance(value,bool):return None
    try:value=float(value)
    except (ValueError,TypeError,OverflowError):return None
    return value if isfinite(value) and 0<=value<=100000 else None


def normalize(value):
    if value is None:return None
    if isinstance(value,StatisticheSofaScore):value=asdict(value)
    if not isinstance(value,Mapping):return None
    result={f.name:number(value.get(f.name)) for f in fields(StatisticheSofaScore)}
    floats={'xg','xgot','xa','distanza_conduzioni_prog','distanza_km','velocita_max'}
    for key,observed in result.items():
        if key not in floats and observed is not None and not observed.is_integer():result[key]=None
    return result


def from_source(metrics):
    return StatisticheSofaScore(**{key:metrics.get(source) for key,source in SOURCE_MAP.items()})


def replacements(data,base_stats,sterility,*,strengthened=False,preserve_controls=False):
    """Return a plan; absent/invalid components leave BASE exactly untouched.

    Existing role safeguards, minute factor, manual observations and external
    calibration stay in the shared engine. No data-availability normalization.
    """
    role=str(data.ruolo or '').upper()
    observed=normalize(data.statistiche_sofascore)
    info={'blocchi_usati':[],'blocchi_fallback':[],'metriche':observed or {},'esclusioni':[]}
    plans=[]
    if observed is None or role=='PORTIERE':
        info['motivo']='dati_avanzati_assenti' if observed is None else 'regole_portiere_invariate'
        return plans,info
    s=observed
    codes={getattr(e,'codice_evento',None) if not isinstance(e,Mapping) else e.get('codice_evento') for e in (data.eventi_manuali or [])}
    def score(key):return (base_stats.get(key) or {}).get('contributo')
    def add(block,remove,terms):
        plans.append({'blocco':block,'sostituisce':remove,'termini':terms});info['blocchi_usati'].append(block)
    def fallback(block):info['blocchi_fallback'].append(block)
    attacking=role=='ATTACCANTE' or str(data.ruolo_tattico or '').casefold() in {'attacking_midfield','trequartista'}
    goals=number(data.gol_totali)
    if goals is not None and not goals.is_integer():goals=None
    if s['xgot'] is not None and goals is not None:
        quality=(.30 if attacking else .35)*s['xgot']+.08*(s['pali_traverse'] or 0)
        quality=min(.50 if attacking else .55,quality)
        waste=0.
        if s['xg'] is not None:
            if 'GOL_SBAGLIATO_CLAM' in codes or (number(data.rigori_sbagliati) or 0)>0 or sterility.get('riduzione_positivi',1.)<1:
                info['esclusioni'].append('spreco_xg_gia_coperto')
            else:waste=-min(.45 if strengthened else .25,(.35 if strengthened else .25)*max(0.,s['xg']-goals-.75))
        add('finalizzazione',['tiri_in_porta_non_gol','tiri_non_nello_specchio'],{'av_qualita_tiri':quality,'av_spreco_xg':waste})
    else:
        fallback('finalizzazione')
        # xG can be available even when xGOT is missing: efficiency is independent.
        if s['xg'] is not None and goals is not None:
            covered='GOL_SBAGLIATO_CLAM' in codes or (number(data.rigori_sbagliati) or 0)>0 or sterility.get('riduzione_positivi',1.)<1
            waste=0. if covered else -min(.45 if strengthened else .25,(.35 if strengthened else .25)*max(0.,s['xg']-goals-.75))
            add('inefficienza',[],{'av_spreco_xg':waste})
    if s['xa'] is not None:
        creativity=min(.65,.55*s['xa']+.06*(s['grandi_occasioni_create'] or 0))
        add('creazione',['passaggi_chiave'],{'av_creazione':creativity})
    else:fallback('creazione')
    total,accurate=s['passaggi_meta_avversaria'],s['precisi_meta_avversaria']
    precision=score('scarto_precisione_passaggi');used_zone=False
    if total is not None and accurate is not None and 0<=accurate<=total and total>=15:
        target={'DIFENSORE':84.,'CENTROCAMPISTA':82.,'ATTACCANTE':80.}[role]
        zone=max(-.35 if strengthened else -.12,min(.15,.01*(100*accurate/total-target)))
        fraction=min(1.,max(0.,(total-15.)/20.))
        precision=(precision or 0.)*(1-fraction)+zone*fraction;used_zone=fraction>0
    long,cross=s['lanci_lunghi_precisi'],s['cross_precisi']
    if used_zone or long is not None or cross is not None:
        distribution=min(.05,.01*(long or 0))+min(.06,.015*(cross or 0))
        positive=max(0.,precision or 0.)+distribution
        scale=min(1.,.20/positive) if positive else 1.
        add('distribuzione',['scarto_precisione_passaggi'],{'av_precisione_meta':(precision or 0.)*(scale if (precision or 0.)>0 else 1.),'av_distribuzione':distribution*scale})
    else:fallback('distribuzione')
    if s['conduzioni_progressive'] is not None:
        add('progressione',[],{'av_progressione':min(.15,.02*s['conduzioni_progressive'])})
    else:fallback('progressione')
    if s['controlli_sbagliati'] is not None:
        controls=-min(.30 if strengthened else .12,(.05 if strengthened else .025)*max(0.,s['controlli_sbagliati']-1))
        if not preserve_controls and codes & {'ERR_NON_GOL','ERR_MOVIMENTO_GOL','ERR_PORTIERE_GOL'}:
            controls=0.;info['esclusioni'].append('controlli_gia_coperti_da_episodio')
        add('controllo',[],{'av_controlli':controls})
    else:fallback('controllo')
    defensive=['interventi_difensivi','intercetti','tiri_respinti','respinte_spazzate']
    if any(s[key] is not None for key in ('palloni_recuperati','spazzate_respinte','contrasti_ultimo_uomo')):
        field=sum(score(key) or 0. for key in defensive if key!='respinte_spazzate')
        clear=(score('respinte_spazzate') or 0.) if s['spazzate_respinte'] is None else {'DIFENSORE':.04,'CENTROCAMPISTA':.03,'ATTACCANTE':.015}[role]*s['spazzate_respinte']
        recovery=min(.08,.01*(s['palloni_recuperati'] or 0))
        last=min(.24,.12*(s['contrasti_ultimo_uomo'] or 0))
        if 'SALVATAGGIO_MIRACOLO' in codes:
            last=0.;info['esclusioni'].append('ultimo_uomo_gia_coperto_da_episodio')
        bound={'DIFENSORE':.85,'CENTROCAMPISTA':.65,'ATTACCANTE':.40}[role]
        add('difesa',defensive,{'av_difesa':min(bound,field+clear+recovery+last)})
    else:fallback('difesa')
    won,lost,air_won,air_lost=(s[k] for k in ('duelli_vinti','duelli_persi','duelli_aerei_vinti','duelli_aerei_persi'))
    if all(v is not None for v in (won,lost,air_won,air_lost)) and won>=air_won and lost>=air_lost:
        weight={'DIFENSORE':.08,'CENTROCAMPISTA':.06,'ATTACCANTE':.04}[role]
        tactical=str(data.ruolo_tattico or '').casefold()
        premium=1.15 if tactical in {'centre_back','left_centre_back','right_centre_back','centre_forward'} else 1.
        ground=(won-air_won)-(lost-air_lost)
        value=weight*ground+weight*premium*(air_won-air_lost)
        limit=.30 if role=='ATTACCANTE' else .40
        add('duelli',['saldo_duelli'],{'av_duelli':max(-(.50 if role=='ATTACCANTE' else .70) if strengthened else -limit,min(limit,value))})
    else:fallback('duelli')
    return plans,info

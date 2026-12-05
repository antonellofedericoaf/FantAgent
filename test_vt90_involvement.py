from copy import deepcopy
from dataclasses import replace
import math
import pytest
from app.analysis.voto_tattica90 import DatiPartita,calcola_vt90
from app.analysis.vt90_involvement import involvement,make_input,references,REFERENCE_VERSION
from app.services.vt90_involvement_context_service import fixture_role_groups

def data(**kwargs):
    values=dict(ruolo='CENTROCAMPISTA',minuti_giocati=90,gol_totali=0,
                assist_totali=0,rigori_procurati=0,passaggi_totali=30,passaggi_precisi=25)
    values.update(kwargs)
    return DatiPartita(**values)

def involvement_input(scale=1):
    center=references()['groups']['Centrocampisti']
    metrics={key:scale*value for key,value in center.items()}
    for total,accurate in [('totalOwnHalfPasses','accurateOwnHalfPasses'),('totalOppositionHalfPasses','accurateOppositionHalfPasses')]:
        metrics[accurate]=metrics.get(total,0)*.95
    return {'reference_version':REFERENCE_VERSION,'source_minutes':90,'source_position':'M',
            'role_group':None,'metrics':metrics}

@pytest.mark.parametrize('scale,expected',[(0,-.4),(1,0),(3,.4)])
def test_involvement_caps_and_neutral_band(scale,expected):
    value,info=involvement(data(coinvolgimento=involvement_input(scale)))
    assert value==pytest.approx(expected)
    assert info['components']['fisico']>=0

@pytest.mark.parametrize('minute,source_minute',[(29,29),(90,100),(None,90),(90,True)])
def test_inconsistent_or_short_minutes_do_not_create_adjustment(minute,source_minute):
    payload=involvement_input(3);payload['source_minutes']=source_minute
    assert involvement(data(minuti_giocati=minute,coinvolgimento=payload))[0] is None

def test_missing_is_not_zero_and_partial_physical_is_not_enough():
    for metrics in [{},{'kilometersCovered':12,'numberOfSprints':30},
                    {'totalProgression':math.nan,'totalOwnHalfPasses':True}]:
        payload=involvement_input();payload['metrics']=metrics
        assert involvement(data(coinvolgimento=payload))[0] is None
    payload=involvement_input();payload['metrics']={'totalProgression':0}
    assert involvement(data(coinvolgimento=payload))[0]==pytest.approx(-.25)

def test_passing_volume_bonus_requires_known_sufficient_accuracy():
    payload=involvement_input(3)
    payload['metrics'].pop('accurateOwnHalfPasses')
    _,info=involvement(data(coinvolgimento=payload))
    assert not info['passing_bonus_allowed'] and info['components']['passaggi']==0

def test_wrong_reference_version_is_not_used():
    payload=involvement_input();payload['reference_version']='future'
    assert involvement(data(coinvolgimento=payload))[0] is None

def test_goalkeeper_rules_remain_unchanged():
    keeper=data(ruolo='PORTIERE',parate=2,gol_subiti=3,dribbling_tentati=3,dribbling_riusciti=0)
    base=calcola_vt90(keeper)
    enriched=calcola_vt90(replace(keeper,coinvolgimento=involvement_input(3),
        statistiche_sofascore={'controlli_sbagliati':15,'duelli_vinti':0,'duelli_persi':20,'duelli_aerei_vinti':0,'duelli_aerei_persi':0}))
    assert enriched.vt90==base.vt90
    assert 'malus_individuali_aggiuntivi' not in enriched.breakdown['statistiche']

def test_extra_negatives_are_differences_bounded_together_and_keep_exclusions():
    advanced={'controlli_sbagliati':20,'duelli_vinti':0,'duelli_persi':25,
              'duelli_aerei_vinti':0,'duelli_aerei_persi':0,'xg':6,
              'passaggi_meta_avversaria':40,'precisi_meta_avversaria':10}
    result=calcola_vt90(data(statistiche_sofascore=advanced,tiri_totali=1,
                           dribbling_tentati=20,dribbling_riusciti=0))
    malus=result.breakdown['malus_individuali']
    assert malus['total']==-.6 and malus['total_before_cap']<-.6
    assert result.breakdown['statistiche']['av_controlli']['contributo']==-.12
    assert malus['components']['controlli']==pytest.approx(-.18)
    assert result.breakdown['livello_3_limitato']>=-1.5
    with_manual=replace(data(statistiche_sofascore={'xg':6,'controlli_sbagliati':6}),
        eventi_manuali=[{'id_partita':1,'id_giocatore':1,'codice_evento':'GOL_SBAGLIATO_CLAM','gravita':'GRAVE'}])
    b=calcola_vt90(with_manual).breakdown
    assert b['malus_individuali']['components']['spreco_xg']==0

def test_failed_dribbles_use_only_extra_difference():
    result=calcola_vt90(data(dribbling_tentati=3,dribbling_riusciti=1))
    stats=result.breakdown['statistiche']
    assert stats['dribbling_falliti']['contributo']==pytest.approx(-.08)
    assert result.breakdown['malus_individuali']['components']['dribbling']==pytest.approx(-.08)
    assert calcola_vt90(data(dribbling_tentati=1,dribbling_riusciti=3)).breakdown['malus_individuali']['components'].get('dribbling') is None

def test_manual_delta_remains_full_after_involvement():
    base=data(coinvolgimento=involvement_input(3))
    event={'id_partita':1,'id_giocatore':1,'codice_evento':'ERR_NON_GOL','gravita':'GRAVISSIMO'}
    before=calcola_vt90(base);after=calcola_vt90(replace(base,eventi_manuali=[event]))
    assert after.voto_algoritmo==pytest.approx(before.voto_algoritmo-.85)

def test_missing_source_and_sv_do_not_become_six():
    assert calcola_vt90(DatiPartita('DIFENSORE',90)).vt90 is None
    assert calcola_vt90(data(minuti_giocati=10,coinvolgimento=involvement_input(3))).vt90 is None

def test_fixture_role_validation_rejects_duplicate_grid_or_player():
    sizes=[1,4,3,3];players=[];pid=1
    for row,size in enumerate(sizes,1):
        for col in range(1,size+1):
            players.append({'player':{'id':pid,'grid':f'{row}:{col}'},'substitute':False});pid+=1
    line={'match_id':1,'formation':'4-3-3','raw_data':{'players':players}}
    assert fixture_role_groups([line])[(1,3)]=='Centrali'
    broken=deepcopy(line);broken['raw_data']['players'][3]['player']['id']=3
    assert fixture_role_groups([broken])=={}
    broken=deepcopy(line);broken['raw_data']['players'][3]['player']['grid']='2:2'
    assert fixture_role_groups([broken])=={}

def test_source_input_keeps_real_zero_and_missing():
    raw=make_input({'minutes':90,'source_position':'D','metrics':{'totalProgression':0}})
    assert raw['metrics']['totalProgression']==0
    assert raw['metrics']['kilometersCovered'] is None

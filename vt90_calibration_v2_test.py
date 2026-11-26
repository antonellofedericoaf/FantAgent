"""Role safeguards, external disagreement and on-pitch evidence regressions."""
from dataclasses import replace
from math import sqrt
import pytest
from app.analysis.voto_tattica90 import calcola_vt90,DatiPartita
from app.analysis.vt90_rules import goalkeeper_terms,calibration_weights,safeguard
from app.services.vt90_context_service import fixture_context
from app.services.vt90_participation import tactical_roles
from vt90_algorithm_test import complete
from vt90_integration_test import fixture,goal


@pytest.mark.parametrize('conceded,impact',[(0,.35),(1,-.1),(2,-.45),(3,-.9),(4,-1.4),(7,-1.4)])
def test_goalkeeper_curve_percentage_and_goal_brackets(conceded,impact):
    terms=goalkeeper_terms(4,conceded,90)
    assert terms['saves_points']==pytest.approx(.45*sqrt(4))
    assert terms['conceded_points']==impact
    if conceded:assert terms['save_percentage']==4/(4+conceded)
    assert goalkeeper_terms(0,0,59)['conceded_points']==0
    assert goalkeeper_terms(None,1,90)['save_percentage_malus'] is None
    assert goalkeeper_terms(1,2,90)['save_percentage_malus']==-.4


@pytest.mark.parametrize('conceded,maximum',[(3,6.5),(4,6.),(8,6.)])
def test_goalkeeper_ceiling_survives_external_high_votes_and_penalty_save_only_relaxes(conceded,maximum):
    data=complete('PORTIERE',gol_subiti=conceded,parate=100,passaggi_chiave=20,voto_api_football=10)
    rated=calcola_vt90(data)
    assert rated.vt90<=maximum and rated.vt90_calibrato<=maximum
    saved=calcola_vt90(replace(data,rigori_parati=1))
    assert saved.vt90<=maximum+.5 and saved.vt90_calibrato<=maximum+.5
    unknown=calcola_vt90(replace(data,rigori_parati=None))
    assert unknown.breakdown['limiti']['soglia'] is None


def test_sterility_discounts_positive_contributions_and_leaves_negatives_intact():
    rated=calcola_vt90(complete(tiri_totali=6,tiri_in_porta=2,passaggi_chiave=2,falli_commessi=3))
    b=rated.breakdown;s=b['sterilita']
    assert s['applicabile'] and s['riduzione_positivi']==.6
    assert b['statistiche']['tiri_in_porta_non_gol']['peso']==.06
    assert b['statistiche']['tiri_non_nello_specchio']['peso']==-.04
    assert b['livello_3_ridistribuito']==pytest.approx(.6*s['positivi_prima']+s['negativi'])
    assert s['negativi']<0
    creative=calcola_vt90(complete(passaggi_chiave=30))
    assert creative.vt90==7.5
    ordinary=calcola_vt90(complete(dribbling_riusciti=30))
    assert ordinary.vt90==7.3
    unknown=calcola_vt90(complete(dribbling_riusciti=30,rigori_procurati=None))
    assert not unknown.breakdown['sterilita']['applicabile'] and unknown.breakdown['limiti']['soglia'] is None
    bonus=calcola_vt90(complete(gol_totali=1,tiri_totali=6,tiri_in_porta=2))
    assert not bonus.breakdown['sterilita']['applicabile']


def test_attacking_midfield_uses_attacker_safeguard_only_with_documented_tactical_role():
    data=complete('CENTROCAMPISTA',ruolo_tattico='attacking_midfield',dribbling_riusciti=30)
    assert calcola_vt90(data).vt90==7.3
    assert calcola_vt90(replace(data,ruolo_tattico=None)).breakdown['limiti']['tipo']=='attenuato'


@pytest.mark.parametrize('conceded,threshold',[(0,7.6),(1,7.1),(2,6.6),(3,6.),(5,6.)])
def test_defender_soft_threshold_is_continuous_bounded_and_does_not_apply_with_assist(conceded,threshold):
    score,info=safeguard(8.8,'DIFENSORE',0,0,None,conceded,0,0)
    assert score==pytest.approx(min(threshold+.5,threshold+.25*(8.8-threshold)))
    assert info['tipo']=='attenuato'
    assert safeguard(8.8,'DIFENSORE',0,1,None,conceded,0,0)[0]==8.8
    assert safeguard(8.8,'DIFENSORE',0,0,None,None,0,0)[0]==8.8


def test_external_transition_is_continuous_weighted_and_never_changes_pure():
    for difference in [0,.799999,.8,1.,1.199999,1.2,2]:
        weights,ref,gap=calibration_weights(7.+difference,6.8,7.3)
        assert ref==pytest.approx(7.) and gap==pytest.approx(difference)
        assert sum(weights.values())==pytest.approx(1.)
        assert .2-1e-9<=1-weights['algoritmo']<=.45+1e-9
        assert weights['api_football']/weights['diretta']==pytest.approx(1.5)
    assert calibration_weights(8.2,7.,None)[0]['api_football']==pytest.approx(.45)
    assert calibration_weights(8.2,None,None)[0]['algoritmo']==1
    data=complete('DIFENSORE',assist_totali=1,passaggi_chiave=3)
    pure=calcola_vt90(data)
    calibrated=calcola_vt90(replace(data,voto_api_football=4,voto_diretta=5))
    assert calibrated.vt90==pure.vt90 and calibrated.vt90_calibrato<calibrated.vt90


def test_new_negative_metrics_are_observed_not_fabricated():
    r=calcola_vt90(complete(dribbling_tentati=3,dribbling_riusciti=1,rigori_causati=1))
    assert r.breakdown['statistiche']['dribbling_falliti']['contributo']==pytest.approx(-.08)
    assert r.breakdown['eventi']['rigori_causati']['contributo']==-.5
    missing=calcola_vt90(DatiPartita('ATTACCANTE',90,gol_totali=0))
    assert missing.breakdown['eventi']['rigori_causati']['contributo'] is None


def timed_fixture(events,goals,minutes=None):
    p=fixture(events,goals)
    minutes=minutes or {11:90,12:90,21:90}
    for group in p['players']:
        for member in group['players']:
            pid=member['player']['id']
            member['statistics']=[{'games':{'minutes':minutes.get(pid,0),'substitute':pid==12 and minutes.get(pid,0)<90},'cards':{'red':0}}]
    return p


def substitution(out,incoming,minute,extra=None):
    return {'type':'subst','detail':'Substitution 1','team':{'id':1},'player':{'id':out},'assist':{'id':incoming},'time':{'elapsed':minute,'extra':extra}}


def test_goals_in_field_use_actual_stint_and_stoppage_time():
    events=[goal(21,2,30),substitution(11,12,60),goal(21,2,70),goal(21,2,90)]
    events[-1]['time']['extra']=5
    result=fixture_context(timed_fixture(events,{'home':0,'away':3},{11:60,12:30,21:90}))
    assert result['on_pitch'][11]['goals_conceded']==1
    assert result['on_pitch'][12]['goals_conceded']==2
    assert result['on_pitch'][21]['goals_conceded']==0


def test_goal_at_substitution_boundary_and_missing_exit_stay_unknown():
    events=[substitution(11,12,60),goal(21,2,60)]
    r=fixture_context(timed_fixture(events,{'home':0,'away':1},{11:60,12:30,21:90}))
    assert r['on_pitch'][11]['goals_conceded'] is None
    assert r['on_pitch'][12]['goals_conceded'] is None
    r=fixture_context(timed_fixture([goal(21,2,70)],{'home':0,'away':1},{11:60,12:0,21:90}))
    assert r['on_pitch'][11]['goals_conceded'] is None


def test_red_card_stops_exposure_and_own_goal_counts_against_actual_team():
    red={'type':'Card','detail':'Red Card','player':{'id':11},'team':{'id':1},'time':{'elapsed':50}}
    p=timed_fixture([goal(11,1,30,'Own Goal'),red,goal(21,2,70)],{'home':0,'away':2},{11:50,12:90,21:90})
    p['players'][0]['players'][0]['statistics'][0]['cards']['red']=1
    r=fixture_context(p)
    assert r['on_pitch'][11]['goals_conceded']==1
    assert r['on_pitch'][12]['goals_conceded']==2
    assert r['on_pitch'][21]['goals_conceded']==0


def test_half_time_extra_minutes_are_ordered_before_second_half():
    g=goal(21,2,45);g['time']['extra']=3
    p=timed_fixture([substitution(11,12,45,2),g,goal(21,2,46)],{'home':0,'away':2},{11:45,12:45,21:90})
    r=fixture_context(p)
    assert r['on_pitch'][11]['goals_conceded']==0
    assert r['on_pitch'][12]['goals_conceded']==2


def test_tactical_role_requires_complete_valid_grid_not_names_or_list_order():
    members=[];pid=100
    for row,count in enumerate([1,4,2,3,1],1):
        for col in range(1,count+1):
            pid+=1;members.append({'player':{'id':pid,'grid':f'{row}:{col}'}})
    p={'lineups':[{'formation':'4-2-3-1','startXI':list(reversed(members))}]}
    assert tactical_roles(p)=={109:'attacking_midfield'}
    members[0]['player']['grid']=None
    assert tactical_roles(p)=={}


def test_zero_penalties_requires_complete_finished_timeline_and_no_contradiction():
    from app.services.vt90_participation import no_penalties_awarded
    from app.services.vt90_service import match_input
    p=timed_fixture([goal(21,2,30)],{'home':0,'away':1})
    p['fixture']['status']['short']='FT'
    ctx=fixture_context(p)
    assert ctx['no_penalties_awarded_teams']==[1,2]
    data=match_input({'position':'forward','minutes':90}, {},ctx,1,11,None)
    assert data.rigori_procurati==0
    assert match_input({'position':'forward','minutes':90},{},{},1,11,None).rigori_procurati is None
    p['players'][0]['players'][0]['statistics'][0]['penalty']={'missed':1}
    assert 1 not in fixture_context(p)['no_penalties_awarded_teams']
    p['fixture']['status']['short']='2H'
    assert no_penalties_awarded(p,p['events'],True)==set()
    p['fixture']['status']['short']='FT'
    assert no_penalties_awarded(p,p['events'],False)==set()
    absent={k:v for k,v in p.items() if k!='events'}
    assert no_penalties_awarded(absent,[],True)==set()


def test_recorded_penalty_does_not_guess_which_player_won_it():
    p=timed_fixture([goal(11,1,30,'Penalty')],{'home':1,'away':0})
    p['fixture']['status']['short']='FT';ctx=fixture_context(p)
    assert 1 not in ctx['no_penalties_awarded_teams']
    from app.services.vt90_service import match_input
    data=match_input({'position':'forward','minutes':90},{},ctx,1,11,None)
    assert data.rigori_procurati is None


def test_unknown_keeper_penalty_saves_can_be_zero_only_with_documented_no_opponent_award():
    from app.services.vt90_service import match_input
    row={'position':'goalkeeper','minutes':90}
    context={'player_teams':{11:1,21:2},'no_penalties_awarded_teams':[1,2]}
    assert match_input(row,{},context,1,11,None).rigori_parati==0
    assert match_input(row,{},context,1,11,None).gol_subiti is None
    context['no_penalties_awarded_teams']=[1]
    assert match_input(row,{},context,1,11,None).rigori_parati is None

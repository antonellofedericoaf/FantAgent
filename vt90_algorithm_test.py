"""Mathematics, missing-value behavior and independence of the pure VT90."""
from dataclasses import replace
import pytest
from app.analysis.voto_tattica90 import DatiPartita, EventoRete, calcola_vt90, clutch_factor, esempi, TARGET_PASSAGGI


def complete(role='ATTACCANTE', **changes):
    values={k:0 for k in DatiPartita.__dataclass_fields__ if k not in {'ruolo','minuti_giocati','lista_gol','lista_assist','voto_api_football','voto_diretta','perc_precisione_passaggi','ruolo_tattico','eventi_manuali'}}
    values.update(ruolo=role,minuti_giocati=90,perc_precisione_passaggi=TARGET_PASSAGGI[role])
    values.update(changes)
    return DatiPartita(**values)


@pytest.mark.parametrize('diff,expected',[(-4,.30),(-2,.30),(-1,1),(0,1),(1,.75),(2,.45),(3,.20),(5,.20)])
def test_clutch(diff,expected):
    assert clutch_factor(max(diff,0),max(-diff,0))==expected


@pytest.mark.parametrize('api,direct,expected',[(None,None,6.0),(8.45,None,6.5),(None,7.5,6.3),(8.45,7.5,6.4)])
def test_benchmark_weights_and_pure_independence(api,direct,expected):
    result=calcola_vt90(complete(voto_api_football=api,voto_diretta=direct))
    assert result.voto_algoritmo==6.0 and result.voto_finale==expected
    assert sum(result.breakdown['calibrazione']['pesi'].values())==pytest.approx(1)


def test_real_example_and_other_two_profiles_run():
    results={name:calcola_vt90(d) for name,d in esempi().items()}
    assert all(r.vt90 is not None and 3<=r.vt90<=10 for r in results.values())
    first=next(iter(results.values()))
    assert first.breakdown['statistiche']['saldo_duelli']['valore']==3
    assert first.breakdown['calibrazione']['pesi']['api_football']==.20


def test_diminishing_second_goal_and_penalty_reduction():
    data=complete(lista_gol=[EventoRete(1,1,False),EventoRete(5,1,False)],gol_totali=2)
    result=calcola_vt90(data)
    assert result.breakdown['livello_2']==1.2
    assert calcola_vt90(replace(data,lista_gol=[EventoRete(1,1,True)],gol_totali=1,gol_su_rigore=1)).breakdown['livello_2']==.8


def test_no_team_result_bonus_or_penalty():
    data=complete('DIFENSORE',interventi_difensivi=10,perc_precisione_passaggi=92)
    assert calcola_vt90(data).voto_algoritmo==pytest.approx(7.29)
    mapping={**data.__dict__,'risultato_squadra':'sconfitta'}
    assert calcola_vt90(mapping).voto_algoritmo==calcola_vt90(data).voto_algoritmo


def test_none_is_not_zero_and_unknown_all_statistics_is_not_fabricated():
    unknown=calcola_vt90(DatiPartita('ATTACCANTE',90))
    assert unknown.vt90 is None
    zero=calcola_vt90(complete())
    missing=calcola_vt90(replace(complete(passaggi_chiave=1),dribbling_subiti=None))
    assert zero.vt90==6.0
    assert missing.breakdown['statistiche']['dribbling_subiti']['contributo'] is None
    assert missing.breakdown['fattore_ridistribuzione']==1
    assert missing.vt90==calcola_vt90(complete(passaggi_chiave=1)).vt90


def test_sv_threshold_exceptions_and_minutes_apply_only_to_field_score():
    assert calcola_vt90(complete(minuti_giocati=14)).vt90 is None
    assert calcola_vt90(complete(minuti_giocati=5,ammonizioni=1)).vt90==5.8
    assert calcola_vt90(complete('PORTIERE',minuti_giocati=5,parate=2)).vt90 is not None
    data=complete(minuti_giocati=15,gol_totali=1,passaggi_chiave=4)
    result=calcola_vt90(data)
    assert result.voto_algoritmo==pytest.approx(6.0+1+15/70)


def test_shots_dont_reward_the_same_goal_twice_and_invalid_counters_stay_missing():
    result=calcola_vt90(complete(gol_totali=2,tiri_totali=3,tiri_in_porta=3))
    assert result.breakdown['statistiche']['tiri_in_porta_non_gol']['valore']==1
    invalid=calcola_vt90(complete(passaggi_totali=10,passaggi_precisi=20,duelli_totali=2,duelli_vinti=3))
    assert invalid.breakdown['statistiche']['scarto_precisione_passaggi']['valore'] is None
    assert invalid.breakdown['statistiche']['saldo_duelli']['valore'] is None


def test_goalkeeper_context_and_bounds():
    normal=calcola_vt90(complete('PORTIERE',gol_subiti=1))
    penalty=calcola_vt90(complete('PORTIERE',gol_subiti=1,gol_subiti_ravvicinati_o_rigore=1))
    assert penalty.voto_algoritmo==normal.voto_algoritmo
    assert normal.breakdown['portiere']['conceded_points']==-.10
    assert calcola_vt90(complete(gol_totali=100)).vt90==10
    assert calcola_vt90(complete(autogol=100)).vt90==3


def test_missing_and_nonfinite_external_votes_never_break_calculation():
    result=calcola_vt90(complete(voto_api_football=float('nan'),voto_diretta=0))
    assert result.voto_finale==6.0
    assert calcola_vt90(replace(complete(),minuti_giocati=None)).vt90 is None

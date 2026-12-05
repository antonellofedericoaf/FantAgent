"""Optional advanced components must preserve BASE and never double count events."""
from dataclasses import replace,asdict
import math
import pytest
from app.analysis.voto_tattica90 import DatiPartita,calcola_vt90
from app.analysis.vt90_advanced import StatisticheSofaScore,from_source
from app.services.vt90_manual_event_service import public_rating,Vt90ManualEventService


def sample(**values):
    return DatiPartita(**dict(ruolo='ATTACCANTE',minuti_giocati=90,gol_totali=0,
        assist_totali=0,rigori_procurati=0,tiri_totali=3,tiri_in_porta=2,
        passaggi_chiave=2,duelli_totali=8,duelli_vinti=5,interventi_difensivi=1,
        **values))


def event(code,severity='GRAVE'):
    return {'id_partita':1,'id_giocatore':1,'codice_evento':code,'gravita':severity}


@pytest.mark.parametrize('advanced',[None,{},StatisticheSofaScore(),
    {'distanza_km':11.,'velocita_max':34.,'sprint':20},
    {'xgot':math.nan,'xa':-1,'conduzioni_progressive':True,'controlli_sbagliati':1.5}])
def test_missing_empty_physical_and_invalid_are_identical_base(advanced):
    data=sample();base=calcola_vt90(data);result=calcola_vt90(replace(data,statistiche_sofascore=advanced))
    assert result.vt90==base.vt90 and result.voto_finale==base.voto_finale
    assert result.breakdown['livello_3_grezzo']==base.breakdown['livello_3_grezzo']
    assert result.breakdown['modalita_calcolo']=='BASE_FALLBACK'


def test_creativity_replaces_keypasses_and_missing_shots_fall_back():
    data=sample(statistiche_sofascore={'xa':.2,'grandi_occasioni_create':2})
    result=calcola_vt90(data);stats=result.breakdown['statistiche']
    assert stats['passaggi_chiave']['contributo']==0
    assert stats['av_creazione']['contributo']==pytest.approx(.23)
    assert stats['tiri_in_porta_non_gol']['contributo']==pytest.approx(.12)
    assert 'finalizzazione' in result.breakdown['avanzate']['blocchi_fallback']
    assert calcola_vt90(replace(data,passaggi_chiave=30)).vt90==result.vt90


def test_known_zero_is_observed_and_does_not_remove_unrelated_metrics():
    result=calcola_vt90(sample(statistiche_sofascore={'xa':0}))
    assert result.breakdown['modalita_calcolo']=='ADVANCED'
    assert result.breakdown['statistiche']['av_creazione']['contributo']==0
    assert result.breakdown['statistiche']['interventi_difensivi']['contributo']==.05


def test_shot_quality_is_bounded_and_persists_when_scoring():
    data=sample(statistiche_sofascore={'xgot':2,'xg':1.2,'pali_traverse':1})
    zero=calcola_vt90(data);goal=calcola_vt90(replace(data,gol_totali=1))
    assert goal.vt90>=zero.vt90
    assert goal.breakdown['statistiche']['av_qualita_tiri']['contributo']==.5
    assert zero.breakdown['statistiche']['tiri_in_porta_non_gol']['contributo']==0
    assert zero.breakdown['statistiche']['av_spreco_xg']['contributo']==pytest.approx(-.1125)


@pytest.mark.parametrize('kind',['manual','penalty','sterility'])
def test_waste_already_penalized_is_not_penalized_again(kind):
    data=sample(statistiche_sofascore={'xgot':1,'xg':2})
    if kind=='manual':data=replace(data,eventi_manuali=[event('GOL_SBAGLIATO_CLAM')])
    if kind=='penalty':data=replace(data,rigori_sbagliati=1)
    if kind=='sterility':data=replace(data,tiri_totali=4)
    result=calcola_vt90(data)
    assert result.breakdown['statistiche']['av_spreco_xg']['contributo']==0


def test_duels_use_one_source_partition_and_never_add_aerial_to_total():
    advanced={'duelli_vinti':7,'duelli_persi':4,'duelli_aerei_vinti':3,'duelli_aerei_persi':1}
    result=calcola_vt90(sample(statistiche_sofascore=advanced))
    stats=result.breakdown['statistiche']
    assert stats['saldo_duelli']['contributo']==0
    assert stats['av_duelli']['contributo']==pytest.approx(.12)
    result=calcola_vt90(sample(statistiche_sofascore={**advanced,'duelli_aerei_vinti':8}))
    assert 'av_duelli' not in result.breakdown['statistiche']
    assert result.breakdown['statistiche']['saldo_duelli']['contributo']==pytest.approx(.08)


def test_defense_replaces_group_once_and_is_bounded():
    result=calcola_vt90(replace(sample(),ruolo='DIFENSORE',interventi_difensivi=10,
        intercetti=10,respinte_spazzate=10,statistiche_sofascore={'spazzate_respinte':10,'palloni_recuperati':10}))
    stats=result.breakdown['statistiche']
    assert stats['av_difesa']['contributo']==.85
    assert all(stats[k]['contributo']==0 for k in ['interventi_difensivi','intercetti','respinte_spazzate'])


def test_loss_total_is_informative_and_controls_survive_separate_error():
    data=sample(statistiche_sofascore={'possessi_persi':100,'controlli_sbagliati':6})
    stats=calcola_vt90(data).breakdown['statistiche'];assert stats['av_controlli']['contributo']==-.12
    guarded=calcola_vt90(replace(data,eventi_manuali=[event('ERR_MOVIMENTO_GOL')]))
    assert guarded.breakdown['statistiche']['av_controlli']['contributo']==-.12
    assert guarded.breakdown['malus_individuali']['components']['controlli']==pytest.approx(-.13)
    assert not any('persi' in k for k in stats)


def test_line_save_does_not_duplicate_last_man_premium():
    result=calcola_vt90(sample(eventi_manuali=[event('SALVATAGGIO_MIRACOLO')],
        statistiche_sofascore={'contrasti_ultimo_uomo':1}))
    assert result.breakdown['statistiche']['av_difesa']['contributo']==.05
    assert result.breakdown['delta_manuale']==.7


def test_manual_stays_full_after_minutes_and_caps_and_external_maximum():
    data=replace(sample(),minuti_giocati=15,tiri_totali=0,tiri_in_porta=0,voto_api_football=9,
        voto_diretta=9,statistiche_sofascore={'xa':.2})
    base=calcola_vt90(data);manual=calcola_vt90(replace(data,eventi_manuali=[event('ERR_NON_GOL','GRAVISSIMO')]))
    assert manual.voto_algoritmo==pytest.approx(base.voto_algoritmo-.85)
    assert manual.breakdown['calibrazione']['pesi']['algoritmo']==.9
    assert not manual.breakdown['calibrazione']['dinamica']
    _,preview,_,_=Vt90ManualEventService._calculate({'input_data':asdict(data)},[event('ERR_NON_GOL','GRAVISSIMO')])
    assert preview.breakdown['modalita_calcolo']=='ADVANCED'


def test_goalkeeper_and_short_substitute_keep_shared_base_rules():
    data=replace(sample(),ruolo='PORTIERE',parate=7,gol_subiti=3)
    advanced=replace(data,statistiche_sofascore={'xgot':4,'xa':1,'palloni_recuperati':8})
    assert calcola_vt90(data).vt90==calcola_vt90(advanced).vt90
    assert calcola_vt90(advanced).breakdown['modalita_calcolo']=='BASE_FALLBACK'
    assert calcola_vt90(replace(sample(),minuti_giocati=10,statistiche_sofascore={'xa':1})).vt90 is None


def test_public_breakdown_hides_private_exclusions_without_mutating_admin():
    data=sample(eventi_manuali=[event('GOL_SBAGLIATO_CLAM')],statistiche_sofascore={'xg':2,'xgot':1})
    result=calcola_vt90(data);admin={'breakdown':result.breakdown,'input_data':asdict(data)}
    public=public_rating(admin)
    assert 'esclusioni' not in public['breakdown']['avanzate']
    assert 'eventi_manuali' not in public['input_data']
    assert admin['breakdown']['avanzate']['esclusioni']


def test_source_mapping_preserves_missing_and_valid_zero():
    result=from_source({'expectedGoals':0,'duelWon':5,'aerialWon':1})
    assert result.xg==0 and result.xgot is None and result.duelli_vinti==5


def test_optional_episode_list_none_does_not_break_advanced():
    data=sample(eventi_manuali=None,statistiche_sofascore={'xa':.2})
    result=calcola_vt90(data)
    assert result.breakdown['modalita_calcolo']=='ADVANCED'
    assert result.breakdown['delta_manuale']==0

"""Offline regressions for source-only special events and manual authority."""
from dataclasses import replace
import math
from unittest.mock import Mock
import pytest
from app.analysis.voto_tattica90 import DatiPartita, calcola_vt90
from app.analysis.vt90_manual_events import EventoManualeGiocatore, manual_breakdown
from app.analysis.vt90_import_policy import normalize_fixture, counter
from app.analysis.vt90_rules import calibration_weights
from app.services.vt90_manual_event_service import Vt90ManualEventService
from vt90_sofascore_drafts_test import sample


def data(**values):
    base = dict(ruolo='ATTACCANTE', minuti_giocati=90, gol_totali=0, assist_totali=1,
                rigori_procurati=0, tiri_totali=6, tiri_in_porta=3, passaggi_chiave=3,
                voto_api_football=6.82, voto_diretta=6.8)
    return DatiPartita(**{**base, **values})


def event(code='ERR_MOVIMENTO_GOL', severity='AUTO_OPTA'):
    return dict(id_partita=1, id_giocatore=2, codice_evento=code, gravita=severity)


@pytest.mark.parametrize('value', [None, True, False, -1, 1.5, math.nan, math.inf, '4', 31])
def test_bad_counters_stay_unknown(value):
    assert counter(value) is None


@pytest.mark.parametrize('value', [1, 4, 30])
def test_only_one_special_event_even_for_high_source_counter(value):
    result = sample({'errorLeadToAGoal':value, 'errorLeadToAShot':value,
                     'bigChanceMissed':value, 'clearanceOffLine':value})
    assert len(result['facts']) == 1 and result['facts'][0]['occurrence'] == 1
    assert result['facts'][0]['raw_count'] == value
    assert result['big_chances'][0]['count'] == value


def test_old_cached_occurrences_are_filtered_and_normalization_is_idempotent():
    facts = []
    for key, code in [('bigChanceMissed','GOL_SBAGLIATO_CLAM'),
                      ('errorLeadToAShot','ERR_NON_GOL'),
                      ('clearanceOffLine','SALVATAGGIO_MIRACOLO'),
                      ('errorLeadToAGoal','ERR_MOVIMENTO_GOL')]:
        for number in range(1,5):
            facts.append(dict(source_player_id=77, player_name='Test', team='Roma',
                              stat_key=key, code=code, raw_count=4, occurrence=number))
    original = {'event_id':1, 'facts':facts}
    result = normalize_fixture(original)
    assert len(result['facts']) == 1
    assert result['big_chances'][0]['count'] == 4
    assert result == normalize_fixture(result)
    assert len(original['facts']) == 16


@pytest.mark.parametrize('code,impact', [('ERR_MOVIMENTO_GOL',-.70),
    ('ERR_PORTIERE_GOL',-.75),('RIGORE_CAUSATO_GOL',-.60),
    ('RIGORE_CAUSATO_NO_GOL',-.30)])
def test_supported_auto_weights_and_duplicates(code, impact):
    values = [event(code), event(code)]
    delta, applied, _ = manual_breakdown(values)
    assert delta == impact and len(applied) == 1


@pytest.mark.parametrize('code', ['GOL_SBAGLIATO_CLAM','ERR_NON_GOL',
                                  'SALVATAGGIO_MIRACOLO','ESPULSIONE_CLAMOROSA'])
def test_retired_special_types_require_manual_severity(code):
    with pytest.raises(ValueError):
        EventoManualeGiocatore(**event(code))
    assert len(manual_breakdown([event(code,'GRAVE'),event(code,'GRAVE')])[1]) == 2


@pytest.mark.parametrize('difference', [-2,-1.2,-1,-.8,0,.8,1,1.2,2])
def test_auto_calibration_uses_absolute_disagreement_between_15_and_45(difference):
    weights,_,_ = calibration_weights(6+difference,6,None,automatic=True)
    expected = .15+.30*max(0,min(1,(abs(difference)-.8)/.4))
    assert weights['api_football'] == pytest.approx(expected)
    assert sum(weights.values()) == pytest.approx(1)


def test_manual_confirmation_changes_weight_without_erasing_source_adjustment():
    automatic = calcola_vt90(data(eventi_manuali=[event()]))
    confirmed = calcola_vt90(data(eventi_manuali=[event(severity='GRAVE')]))
    assert automatic.breakdown['calibrazione']['regola'] == 'auto_opta_15_45'
    assert automatic.breakdown['calibrazione']['pesi']['algoritmo'] <= .85
    assert confirmed.breakdown['calibrazione']['pesi'] == {'algoritmo':.9,'api_football':.06,'diretta':.04}
    assert confirmed.voto_algoritmo == pytest.approx(automatic.voto_algoritmo-.4)


def test_any_manual_event_enforces_10_percent_even_if_adjustments_cancel():
    events = [event('GOL_SBAGLIATO_CLAM','GRAVE'),event('SALVATAGGIO_MIRACOLO','GRAVE')]
    result = calcola_vt90(data(eventi_manuali=events))
    assert result.breakdown['delta_manuale'] == 0
    assert result.breakdown['calibrazione']['pesi']['algoritmo'] == .9
    result = calcola_vt90(data(eventi_manuali=events+[event()]))
    assert result.breakdown['calibrazione']['pesi']['algoritmo'] == .9


@pytest.mark.parametrize('missed,expected', [(0,0),(1,-.1),(2,-.2),(4,-.3),(20,-.3)])
def test_missed_chances_are_only_small_bounded_level3_terms(missed, expected):
    result = calcola_vt90(data(grandi_occasioni_mancate=missed))
    assert not result.breakdown['eventi_manuali']
    assert result.breakdown['delta_manuale'] == 0
    assert result.breakdown['statistiche']['occasioni_mancate_fallback']['contributo'] == pytest.approx(expected)


def test_xg_suppresses_count_fallback_even_without_xgot():
    result = calcola_vt90(data(grandi_occasioni_mancate=4, statistiche_sofascore={'xg':2}))
    assert 'occasioni_mancate_fallback' not in result.breakdown['statistiche']
    assert result.breakdown['statistiche']['av_spreco_xg']['contributo'] == -.25
    assert result.breakdown['modalita_calcolo'] == 'ADVANCED'


def test_explicit_manual_miss_or_missed_penalty_prevents_repeated_efficiency_malus():
    for changes in ({'eventi_manuali':[event('GOL_SBAGLIATO_CLAM','GRAVE')]},
                    {'rigori_sbagliati':1}):
        result = calcola_vt90(data(grandi_occasioni_mancate=4, **changes))
        assert 'occasioni_mancate_fallback' not in result.breakdown['statistiche']


def test_auto_without_benchmarks_remains_pure_and_manual_api_cannot_claim_auto():
    result = calcola_vt90(data(voto_api_football=None,voto_diretta=None,eventi_manuali=[event()]))
    assert result.voto_finale == result.vt90
    with pytest.raises(ValueError, match='manuale'):
        Vt90ManualEventService(Mock()).save({**event(),'note_opzionali':None},84)


@pytest.mark.parametrize("ready", [True, False])
def test_source_application_prepares_stale_votes_locally_without_provider(ready):
    from contextlib import contextmanager
    from app.services.vt90_draft_import_service import Vt90DraftImportService
    connection = Mock()
    first,second = Mock(),Mock()
    first.scalar.return_value = True
    second.scalar.return_value = ready
    connection.execute.side_effect = [first,second]
    engine = Mock()
    @contextmanager
    def connect():
        yield connection
    engine.connect = connect
    client = Mock()
    service = Vt90DraftImportService(engine, client=client, log=Mock())
    from unittest.mock import patch
    with patch("app.services.vt90_service.Vt90Service") as votes:
        votes.version.return_value = "local-version"
        service._prepare_votes("2026-2027")
        assert votes.return_value.recompute.call_count == (0 if ready else 1)
        if not ready:votes.return_value.recompute.assert_called_once_with("2026-2027")
    assert not client.mock_calls


def test_no_pending_special_events_do_not_recalculate_votes():
    from contextlib import contextmanager
    from app.services.vt90_draft_import_service import Vt90DraftImportService
    from unittest.mock import patch
    connection = Mock()
    connection.execute.return_value.scalar.return_value = False
    engine = Mock()
    @contextmanager
    def connect():
        yield connection
    engine.connect = connect
    with patch("app.services.vt90_service.Vt90Service") as votes:
        Vt90DraftImportService(engine, client=Mock())._prepare_votes("2026-2027")
        votes.assert_not_called()

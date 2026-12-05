"""Manual severity, full impact, privacy and admin authorization contracts."""
from dataclasses import replace,asdict
from unittest.mock import patch
from uuid import uuid4
import pytest
from app.analysis.vt90_manual_events import EventoManualeGiocatore,EVENTI_MANUALI
from app.analysis.voto_tattica90 import calcola_vt90
from app.services.vt90_manual_event_service import public_rating
from vt90_algorithm_test import complete


@pytest.fixture(autouse=True)
def mocked_auth_uses_local_provider(monkeypatch):
    # These tests mock AuthService, so use its local path regardless of live Clerk configuration.
    monkeypatch.setenv("AUTH_PROVIDER","local")


def episode(code='ERR_MOVIMENTO_GOL',severity='GRAVE',note=None):
    return EventoManualeGiocatore(4430,477,code,severity,note)


@pytest.mark.parametrize('code,grave,very',[('ERR_PORTIERE_GOL',-1.2,-1.95),('ERR_MOVIMENTO_GOL',-1.1,-1.8),('ERR_NON_GOL',-.5,-.85),('GOL_SBAGLIATO_CLAM',-.7,-1.15),('RIGORE_CAUSATO_GOL',-.6,-1),('RIGORE_CAUSATO_NO_GOL',-.3,-.55),('ESPULSIONE_CLAMOROSA',-.7,-1.2),('SALVATAGGIO_MIRACOLO',.7,1.15)])
def test_exact_matrix_and_default_severity(code,grave,very):
    base=complete('DIFENSORE',assist_totali=1)
    for severity,impact in [('GRAVE',grave),('GRAVISSIMO',very)]:
        result=calcola_vt90(replace(base,eventi_manuali=[episode(code,severity)]))
        assert result.voto_algoritmo==pytest.approx(calcola_vt90(base).voto_algoritmo+impact)
        assert result.breakdown['delta_manuale']==impact
        assert result.breakdown['dettaglio_voto']==[f'{code} [{severity}] ({impact:+.2f})']
    assert episode(code).gravita=='GRAVE'


def test_short_stint_manual_delta_bypasses_minutes_and_statistical_caps():
    for minute in [5,15,85,90]:
        data=complete('DIFENSORE',minuti_giocati=minute,assist_totali=1,eventi_manuali=[episode(severity='GRAVISSIMO')])
        result=calcola_vt90(data)
        assert result.voto_algoritmo==pytest.approx(6.0+.7-1.8)
    many=complete('DIFENSORE',interventi_difensivi=100,assist_totali=1,eventi_manuali=[episode()])
    assert calcola_vt90(many).voto_algoritmo==pytest.approx(6.0+.7+2.5-1.1)


def test_manual_positive_observation_is_not_erased_by_role_ceiling():
    data=complete('DIFENSORE',gol_subiti_in_campo=5,interventi_difensivi=100,voto_api_football=9)
    baseline=calcola_vt90(data)
    rated=calcola_vt90(replace(data,eventi_manuali=[episode('SALVATAGGIO_MIRACOLO','GRAVISSIMO')]))
    assert rated.voto_algoritmo==pytest.approx(baseline.voto_algoritmo+1.15)
    assert rated.voto_finale>baseline.breakdown['limiti']['limite_finale']


def test_manual_clamp_occurs_after_addition_and_external_weight_is_fixed():
    data=complete('ATTACCANTE',gol_totali=5,eventi_manuali=[episode(severity='GRAVISSIMO')],voto_api_football=3,voto_diretta=4)
    r=calcola_vt90(data)
    assert r.voto_algoritmo==pytest.approx(6.0+5-1.8)
    assert r.breakdown['calibrazione']['pesi']=={'algoritmo':.9,'api_football':.06,'diretta':.04}
    assert r.breakdown['calibrazione']['dinamica'] is False
    assert calcola_vt90(replace(data,eventi_manuali=[episode()]*100)).vt90==3
    assert calcola_vt90(replace(data,eventi_manuali=[episode('SALVATAGGIO_MIRACOLO')]*100)).vt90==10


def test_zero_sum_keeps_trace_and_manual_external_policy():
    r=calcola_vt90(complete(eventi_manuali=[episode('GOL_SBAGLIATO_CLAM'),episode('SALVATAGGIO_MIRACOLO')],voto_api_football=6.3))
    assert r.breakdown['delta_manuale']==0
    assert len(r.breakdown['dettaglio_voto'])==2
    assert r.breakdown['calibrazione']['pesi']['api_football']==.1
    only=calcola_vt90(complete(eventi_manuali=[episode()],voto_diretta=9))
    assert only.breakdown['calibrazione']['pesi']=={'algoritmo':.9,'api_football':0.,'diretta':.1}
    no_external=calcola_vt90(complete(eventi_manuali=[episode()]))
    assert no_external.voto_finale==no_external.vt90


def test_invalid_events_are_rejected_and_notes_do_not_leak():
    with pytest.raises(ValueError):episode('FAKE')
    with pytest.raises(ValueError):episode(severity='NORMAL')
    with pytest.raises(ValueError):calcola_vt90(complete(eventi_manuali=[episode(),replace(episode(),id_giocatore=478)]))
    source={'input_data':{'eventi_manuali':[asdict(episode(note='PRIVATE'))]},'breakdown':{'eventi_manuali':[asdict(episode(note='PRIVATE'))],'delta_manuale':-1.1,'dettaglio_voto':['PRIVATE'],'base':6.3},'vt90':5.2}
    sanitized=public_rating(source)
    assert 'PRIVATE' not in str(sanitized) and sanitized['vt90']==5.2
    assert 'PRIVATE' in str(source)


@pytest.mark.parametrize('user,expected',[(None,401),({'id':901,'role':'user','plan':'basic','status':'active'},403),({'id':901,'role':'user','plan':'premium','status':'active'},403),({'id':901,'role':'admin','plan':'premium','status':'suspended'},403)])
def test_manual_routes_cannot_be_used_by_non_admin_or_suspended_users(user,expected):
    from fastapi.testclient import TestClient
    from app.web import main
    client=TestClient(main.app)
    with patch.object(main.AuthService,'user_from_request',return_value=user),patch.object(main.AnalyticsService,'record'),patch('app.web.vt90_manual_routes.Vt90ManualEventService') as service:
        for method,path in [('get','/matches?season=2026-2027'),('get','/matches/4430'),('get','/manual-events/catalogue'),('post','/manual-events/preview'),('post','/manual-events'),('patch','/manual-events/1'),('delete','/manual-events/1?revision=1'),('get','/drafts?season=2026-2027'),('post','/drafts/import'),('post','/drafts/approve-selected'),('post','/drafts/1/approve'),('post','/drafts/1/dismiss'),('post','/drafts/1/reopen'),('post','/drafts/1/severity'),('post','/drafts/1/remove')]:
            kwargs={'json':{}} if method in {'post','patch'} else {}
            assert getattr(client,method)('/api/admin/vt90'+path,**kwargs).status_code==expected
        service.assert_not_called()


def test_admin_creation_defaults_grave_and_rejects_custom_impact_or_invalid_severity():
    from fastapi.testclient import TestClient
    from app.web import main
    client=TestClient(main.app);user={'id':84,'role':'admin','plan':'premium','status':'active'}
    body={**asdict(episode()),'request_id':str(uuid4())};body.pop('gravita')
    with patch.object(main.AuthService,'user_from_request',return_value=user),patch.object(main.AnalyticsService,'record'),patch('app.web.vt90_manual_routes.Vt90ManualEventService.save',return_value={}) as save:
        assert client.post('/api/admin/vt90/manual-events',json=body).status_code==201
        assert save.call_args.args[0]['gravita']=='GRAVE' and save.call_args.args[1]==84
        assert client.post('/api/admin/vt90/manual-events',json={**body,'gravita':'ALTRO'}).status_code==422
        assert client.post('/api/admin/vt90/manual-events',json={**body,'impatto':-99}).status_code==422
        assert client.post('/api/admin/vt90/manual-events',json={**body,'id_giocatore':True}).status_code==422


@pytest.mark.parametrize('role',['user','admin'])
def test_normal_vote_endpoint_hides_manual_notes_except_for_admin(role):
    from fastapi.testclient import TestClient
    from app.web import main
    user={'id':84,'role':role,'plan':'premium','status':'active'}
    value={'input_data':{'eventi_manuali':[asdict(episode(note='SECRET NOTE'))]},'breakdown':{'eventi_manuali':[asdict(episode(note='SECRET NOTE'))],'dettaglio_voto':['SECRET NOTE'],'delta_manuale':-1.1},'vt90':6.7}
    with patch.object(main.AuthService,'user_from_request',return_value=user),patch.object(main.AnalyticsService,'record'),patch('app.web.vt90_routes.Vt90Service.detail',return_value=value):
        r=TestClient(main.app).get('/api/vt90/players/477/matches/4430?season=2026-2027')
        assert r.status_code==200 and ('SECRET NOTE' in r.text)==(role=='admin')

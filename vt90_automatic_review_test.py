"""Automatic imports and administrator overrides keep separate responsibilities."""
from contextlib import contextmanager
from unittest.mock import Mock,patch
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.collectors.sofascore_review import SofaReviewUnavailable
from app.services.vt90_draft_import_service import Vt90DraftImportService
from app.services.vt90_draft_review_service import Vt90DraftReviewService
from app.services.vt90_manual_event_service import Vt90ManualEventService


def fake_engine():
    connection=Mock();connection.execute.return_value.scalar.return_value=True
    engine=Mock()
    @contextmanager
    def connect():yield connection
    engine.connect=connect;engine.begin=connect
    return engine,connection


def test_unfiltered_import_covers_all_completed_rounds_and_caches_older_rounds():
    engine,_=fake_engine();service=Vt90DraftImportService(engine,client=Mock(),log=Mock())
    with patch.object(service,'completed_rounds',return_value=[1,2,3]),patch.object(service,'_round_events',return_value=[]) as rounds,patch.object(service,'_apply'):
        result=service.run('2026-2027')
    assert result['status']=='completed' and result['round'] is None and result['rounds']==[1,2,3]
    assert [call.args[3] for call in rounds.call_args_list]==[1,2,3]
    assert [call.args[5] for call in rounds.call_args_list]==[604800,1800,1800]


def test_explicit_cli_round_remains_possible_and_provider_failure_stops_calls():
    engine,_=fake_engine();service=Vt90DraftImportService(engine,client=Mock(),log=Mock())
    with patch.object(service,'completed_rounds',return_value=[1,2,3]),patch.object(service,'_round_events',side_effect=SofaReviewUnavailable('403')) as rounds,patch.object(service,'_apply') as apply:
        result=service.run('2026-2027',2)
    assert result['status']=='failed' and result['rounds']==[2]
    assert rounds.call_count==1 and apply.call_count==1


def test_automatic_pending_uses_system_actor_and_preserves_unresolved():
    engine,connection=fake_engine();connection.execute.return_value.mappings.return_value=[{'id':7,'revision':2}]
    connection.execute.return_value.scalar.return_value=3
    service=Vt90DraftReviewService(engine)
    with patch('app.services.vt90_draft_store.Vt90DraftStore.reconcile_pending',return_value=[]),patch.object(service,'approve_many',return_value={'approved':[{'id':7}],'errors':[],'approved_count':1,'error_count':0}) as batch:
        result=service.apply_pending('2026-2027')
    batch.assert_called_once_with([{'id':7,'revision':2}],None,automatic=True)
    assert result['approved_count']==1 and result['unresolved']==3


def test_non_system_manual_events_require_an_actor():
    with pytest.raises(ValueError,match='Autore'):
        Vt90ManualEventService(Mock()).save({},None)


def test_admin_correction_routes_and_import_ignore_view_round():
    from app.web import vt90_manual_routes as routes
    app=FastAPI();app.include_router(routes.router);client=TestClient(app)
    with patch.object(routes,'admin',return_value={'id':84}),patch.object(Vt90DraftReviewService,'revise_applied',return_value={'votes':{}}) as revise:
        response=client.post('/api/admin/vt90/drafts/7/severity',json={'revision':3,'gravita':'GRAVISSIMO'})
        assert response.status_code==200 and response.headers['cache-control']=='private, no-store'
        revise.assert_called_with(7,84,3,severity='GRAVISSIMO')
        response=client.post('/api/admin/vt90/drafts/7/remove',json={'revision':4})
        assert response.status_code==200;revise.assert_called_with(7,84,4,remove=True)
        assert client.post('/api/admin/vt90/drafts/7/severity',json={'revision':3,'gravita':'MOLTO'}).status_code==422
    with patch.object(routes,'admin',return_value={'id':84}),patch('app.services.web_job_service.WebJobService.start_vt90_drafts',return_value={'id':'job'}) as start:
        response=client.post('/api/admin/vt90/drafts/import',json={'season':'2026-2027','round':2})
        assert response.status_code==202;start.assert_called_once_with('2026-2027',None,False)

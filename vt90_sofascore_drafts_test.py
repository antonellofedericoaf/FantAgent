"""Critical suggestions, identity candidates and non-fatal update integration."""
from unittest.mock import Mock,patch
from types import SimpleNamespace
import pytest
from app.collectors.sofascore_review import extract_facts,SofaReviewClient,SofaReviewUnavailable
from app.services.vt90_draft_store import Vt90DraftStore


def sample(stats,position='D',incidents=None):
    event={'id':123,'startTimestamp':1795280400,'homeTeam':{'name':'Parma'},'awayTeam':{'name':'AS Roma'}}
    lineups={'home':{'players':[{'player':{'id':77,'name':'Mariano Troilo','position':position},'statistics':{'minutesPlayed':90,**stats}}]},'away':{'players':[]}}
    return extract_facts(event,lineups,{'incidents':incidents or []})


def test_one_draft_per_occurrence_and_zero_unknown_bench_do_not_become_errors():
    r=sample({'errorLeadToAGoal':1,'errorLeadToAShot':0,'bigChanceMissed':2,'penaltyConceded':None})
    assert len(r['facts'])==3
    assert [f['occurrence'] for f in r['facts'] if f['stat_key']=='bigChanceMissed']==[1,2]
    assert r['facts'][0]['code']=='ERR_MOVIMENTO_GOL'
    assert '77:errorLeadToAShot' in r['coverage'] and '77:penaltyConceded' not in r['coverage']
    assert sample({'errorLeadToAGoal':0})['facts']==[]
    assert sample({'errorLeadToAGoal':'1'})['facts']==[]
    assert sample({'errorLeadToAGoal':1},position='G')['facts'][0]['code']=='ERR_PORTIERE_GOL'


def test_penalty_outcome_requires_unambiguous_opponent_incident():
    goal={'incidentType':'goal','incidentClass':'penalty','isHome':False,'time':60,'id':1}
    assert sample({'penaltyConceded':1},incidents=[goal])['facts'][0]['code']=='RIGORE_CAUSATO_GOL'
    saved={**goal,'incidentType':'penalty','incidentClass':'saved'}
    assert sample({'penaltyConceded':1},incidents=[saved])['facts'][0]['code']=='RIGORE_CAUSATO_NO_GOL'
    assert sample({'penaltyConceded':1},incidents=[goal,{**goal,'id':2}])['facts'][0]['code'] is None
    assert sample({'penaltyConceded':1},incidents=[{**goal,'isHome':True}])['facts'][0]['code'] is None
    assert sample({'penaltyConceded':2},incidents=[goal])['facts'][0]['code'] is None


def test_error_counters_may_overlap_and_big_chances_require_human_review():
    r=sample({'errorLeadToAGoal':1,'errorLeadToAShot':1,'bigChanceMissed':1,'clearanceOffLine':1})
    assert all(f['warnings'] for f in r['facts'] if f['stat_key']!='clearanceOffLine')
    assert next(f for f in r['facts'] if f['stat_key']=='clearanceOffLine')['code']=='SALVATAGGIO_MIRACOLO'


def test_no_retry_after_forbidden_and_polite_spacing():
    session=Mock();session.get.return_value=SimpleNamespace(status_code=403)
    client=SofaReviewClient(session=session,sleep=Mock(),clock=lambda:0)
    with pytest.raises(SofaReviewUnavailable,match='403'):client.get('/event/1/lineups')
    assert session.get.call_count==1
    session.get.return_value=SimpleNamespace(status_code=200,json=lambda:{})
    client.get('/event/1/incidents')
    assert 2<=client.sleep.call_args.args[0]<=3.5


def test_identity_candidates_need_fixture_team_and_unique_exact_name():
    fixture={'event_id':123,'home':'Parma','away':'AS Roma','date':'2026-11-21'};fact={'source_player_id':77,'team':'Parma','player_name':'Mariano Troilo'}
    player={'match_id':4430,'date':'21.11.26','home_team':'Parma','away_team':'Roma','player_id':477,'player':'Troilo Mariano','team':'Parma'}
    assert Vt90DraftStore.resolve(fixture,fact,[player],{}, {})==(4430,477,'exact_candidate')
    assert Vt90DraftStore.resolve(fixture,fact,[player,{**player,'player_id':999}],{}, {})[1] is None
    assert Vt90DraftStore.resolve(fixture,fact,[{**player,'date':'20.11.26'}],{}, {})[0] is None
    assert Vt90DraftStore.resolve(fixture,fact,[{**player,'team':'Roma'}],{}, {})[1] is None


def test_update_wrapper_preserves_primary_exit_code_and_does_not_import_after_failure():
    from app.web import import_with_review as wrapper
    for code in [0,2]:
        with patch('sys.argv',['wrapper','--season','2026-2027','--','python','source.py']),patch.object(wrapper.subprocess,'run',return_value=SimpleNamespace(returncode=code)),patch.object(wrapper,'run_after_import',return_value={'status':'failed'}) as review:
            assert wrapper.main()==code
            assert review.call_count==(1 if code==0 else 0)
    with patch('app.services.vt90_draft_import_service.Vt90DraftImportService.run',side_effect=RuntimeError('offline')):
        assert wrapper.run_after_import('2026-2027',log=Mock())['status']=='failed'


def test_web_import_is_wrapped_once_and_draft_import_does_not_recurse(tmp_path):
    from app.services.web_job_service import WebJobService
    service=WebJobService()
    with patch.object(service,'LOG_DIR',tmp_path),patch('app.services.web_job_service.subprocess.Popen') as process:
        process.return_value.pid=54321
        for kind,command in [('update-all',['python','-m','app.web.update_all','--season','2026-2027']),('vt90-drafts',['python','-m','app.web.import_vt90_drafts','--season','2026-2027'])]:
            job=service._spawn(command,kind,'2026-2027');launched=process.call_args.args[0]
            assert ('app.web.import_with_review' in launched)==(kind=='update-all')
            if kind=='update-all':assert launched[launched.index('--')+1:]==command
            row=service._jobs.pop(job['id']);row['_log'].close()


def test_bulk_selection_rejects_empty_oversized_and_repeated_ids():
    from app.services.vt90_draft_review_service import Vt90DraftReviewService
    service=Vt90DraftReviewService(engine=Mock())
    for items in [[],[{'id':1,'revision':1}]*2,[{'id':n,'revision':1} for n in range(501)]]:
        with pytest.raises(ValueError):service.approve_many(items,84)


def test_bulk_conflicts_and_missing_identity_do_not_prevent_other_approvals():
    from contextlib import contextmanager
    from app.services.vt90_draft_review_service import Vt90DraftReviewService,ManualEventConflict
    from app.services.vt90_manual_event_service import Vt90ManualEventService
    template={'id':1,'season':'2026-2027','id_partita':4430,'id_giocatore':477,'suggested_code':'ERR_MOVIMENTO_GOL',
              'gravita':'GRAVE','stat_key':'errorLeadToAGoal','raw_count':1,'occurrence':1,'source_event_id':123,'raw_details':{'warnings':[]}}
    drafts=[dict(template),{**template,'id':2,'id_giocatore':None},{**template,'id':3}]
    connection=Mock()
    connection.execute.return_value.mappings.return_value.first.side_effect=drafts
    engine=Mock()
    @contextmanager
    def connect():yield connection
    engine.connect=connect
    service=Vt90DraftReviewService(engine)
    with patch.object(service,'approve',side_effect=[ManualEventConflict('Gia confermata'),{'event':{'id':99}}]) as approve,patch.object(Vt90ManualEventService,'_invalidate') as invalidate:
        result=service.approve_many([{'id':i,'revision':4} for i in [1,2,3]],84)
        assert result['approved']==[{'id':3,'manual_event_id':99}]
        assert [e['id'] for e in result['errors']]==[1,2]
        assert approve.call_args.args[1]['gravita']=='GRAVE'
        assert approve.call_args.kwargs=={'invalidate':False}
        invalidate.assert_called_once_with('2026-2027')


def test_bulk_endpoint_validates_and_passes_only_ids_and_revisions():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.web import vt90_manual_routes as routes
    app=FastAPI();app.include_router(routes.router)
    client=TestClient(app)
    with patch.object(routes,'admin',return_value={'id':84}),patch('app.services.vt90_draft_review_service.Vt90DraftReviewService.approve_many',return_value={'approved_count':2}) as approve:
        response=client.post('/api/admin/vt90/drafts/approve-selected',json={'items':[{'id':1,'revision':2},{'id':3,'revision':1}]})
        assert response.status_code==200 and response.headers['cache-control']=='private, no-store'
        approve.assert_called_once_with([{'id':1,'revision':2},{'id':3,'revision':1}],84)
        for body in [{'items':[]},{'items':[{'id':True,'revision':1}]},{'items':[{'id':1,'revision':1,'gravita':'GRAVISSIMO'}]}]:
            assert client.post('/api/admin/vt90/drafts/approve-selected',json=body).status_code==422


def test_short_names_and_missing_middle_names_are_unique_team_fixture_candidates():
    fixture={'event_id':123,'home':'Genoa','away':'Sassuolo','date':'2026-11-21'}
    player={'match_id':4478,'date':'21.11.26','home_team':'Genoa','away_team':'Sassuolo','player_id':255,'player':'Amorim','team':'Genoa'}
    fact={'source_player_id':77,'team':'Genoa','player_name':'Alexsandro Amorim'}
    assert Vt90DraftStore.resolve(fixture,fact,[player],{}, {})==(4478,255,'short_name_candidate')
    assert Vt90DraftStore.resolve(fixture,fact,[{**player,'player':'Alexsandro'}],{}, {})[1] is None
    assert Vt90DraftStore.resolve(fixture,fact,[player,{**player,'player_id':999}],{}, {})[1] is None
    assert Vt90DraftStore.resolve(fixture,fact,[{**player,'team':'Sassuolo'}],{}, {})[1] is None
    fact['player_name']='Mikael Ellertsson'
    assert Vt90DraftStore.resolve(fixture,fact,[{**player,'player':'Ellertsson Mikael Egill'}],{}, {})[1]==255
    assert Vt90DraftStore.resolve(fixture,fact,[{**player,'player':'Ellertsson Johan'}],{}, {})[1] is None


@pytest.mark.parametrize('source,local',[
    ('Kieron Bowie','K. Bowie'),('Álex Jiménez','Jimenez Alejandro'),('Duje Ćaleta-Car','Caleta-Car Duje'),
    ('Manga Foe Ondoa','F. Ondoa'),('Pedro Gonçalves','Pote'),('Matias Moreno','Moreno Matias'),
    ('Zé Pedro','Pedro Jose'),('Christos Mandas','Mandas Christos'),('Giorgio Cittadini','Cittadini Giorgio'),
    ('Duje Ćaleta–Car','Caleta Car Duje'),('Mikael Ellertsson','Ellertsson Mikael Egill')])
def test_admin_reported_names_match_only_a_unique_participant(source,local):
    fixture={'event_id':123,'home':'Parma','away':'AS Roma','date':'2026-11-21'}
    fact={'source_player_id':77,'team':'Parma','player_name':source}
    player={'match_id':4430,'date':'21.11.26','home_team':'Parma','away_team':'Roma','player_id':477,'player':local,'team':'Parma'}
    assert Vt90DraftStore.resolve(fixture,fact,[player],{}, {})[1]==477
    assert Vt90DraftStore.resolve(fixture,fact,[player,{**player,'player_id':999}],{}, {})[1] is None
    assert Vt90DraftStore.resolve(fixture,fact,[{**player,'team':'Roma'}],{}, {})[1] is None
    assert Vt90DraftStore.resolve(fixture,fact,[{**player,'date':'20.11.26'}],{}, {})[1] is None


@pytest.mark.parametrize('source,local',[
    ('Kieron Bowie','J. Bowie'),('Manga Foe Ondoa','X. Ondoa'),('Álex Perez','Perez Alejandro'),
    ('Kieron Bowie','Kieron Bowen'),('Kieron Bowie','K. B.')])
def test_name_variants_do_not_guess_different_names_or_unanchored_initials(source,local):
    fixture={'event_id':123,'home':'Parma','away':'AS Roma','date':'2026-11-21'}
    fact={'source_player_id':77,'team':'Parma','player_name':source}
    player={'match_id':4430,'date':'21.11.26','home_team':'Parma','away_team':'Roma','player_id':477,'player':local,'team':'Parma'}
    assert Vt90DraftStore.resolve(fixture,fact,[player],{}, {})[1] is None


def test_confirmed_identity_wins_over_name_aliases_in_the_same_fixture_team():
    fixture={'event_id':123,'home':'Parma','away':'AS Roma','date':'2026-11-21'}
    fact={'source_player_id':77,'team':'Parma','player_name':'Pedro Gonçalves'}
    player={'match_id':4430,'date':'21.11.26','home_team':'Parma','away_team':'Roma','player_id':477,'player':'Altro nome confermato','team':'Parma'}
    assert Vt90DraftStore.resolve(fixture,fact,[player],{}, {77:477})==(4430,477,'confirmed_identity')

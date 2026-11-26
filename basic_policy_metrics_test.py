"""Trial accounting, individual metrics and lineup evidence use local fixtures only."""
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from unittest.mock import patch,Mock
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine,text
from app.services.entitlement_service import EntitlementService as E
from app.services.plan_settings_service import PlanSettingsService as Settings
from app.services.player_performance_metrics import fixture_indicators
from app.services.lineup_crosscheck_service import LineupCrosscheckService
from app.services.player_identity_service import match_strength
from app.services.probable_lineup_service import ProbableLineupService

BASIC={'id':41,'role':'user','plan':'basic','status':'active'}

@pytest.fixture
def quota_db(monkeypatch):
    engine=create_engine('sqlite://')
    with engine.begin() as c:c.execute(text('CREATE TABLE entitlement_lifetime_usage(user_id INTEGER,feature TEXT,used INTEGER,PRIMARY KEY(user_id,feature))'))
    monkeypatch.setattr('app.services.entitlement_service.engine',engine)
    monkeypatch.setattr(Settings,'get',classmethod(lambda cls:{'price_cents':899,'revision':1,'limits':dict(cls.DEFAULT_LIMITS)}))
    yield engine
    engine.dispose()

@pytest.mark.parametrize('feature',['squad_create','squad_save','squad_evaluate','squad_advice'])
def test_basic_success_once_failure_refunded_and_other_user_independent(quota_db,feature):
    with pytest.raises(ValueError):
        with E.operation(BASIC,feature):raise ValueError('Invalid input')
    with E.operation(BASIC,feature) as allowed:assert allowed
    with pytest.raises(HTTPException) as error:
        with E.operation(BASIC,feature):pass
    assert error.value.status_code==403 and error.value.detail['feature']==feature
    with E.operation({**BASIC,'id':42},feature) as allowed:assert allowed
    with E.operation(BASIC,feature,optional=True) as allowed:assert not allowed


def test_custom_zero_disables_trial_and_premium_bypasses_storage(quota_db,monkeypatch):
    caps={**Settings.DEFAULT_LIMITS,'squad_create':0}
    monkeypatch.setattr(Settings,'get',classmethod(lambda cls:{'limits':caps}))
    with pytest.raises(HTTPException):
        with E.operation(BASIC,'squad_create'):pass
    for _ in range(3):
        with E.operation({**BASIC,'plan':'premium'},'squad_create'):pass
    with quota_db.connect() as c:assert c.execute(text('SELECT COUNT(*) FROM entitlement_lifetime_usage')).scalar()==0


def test_individual_metrics_distinguish_null_zero_and_invalid_duels():
    row=fixture_indicators({'api_football':{'passes':{'total':53,'key':2},'dribbles':{'attempts':4,'success':3},'duels':{'total':12,'won':9},'fouls':{'committed':0,'drawn':2}}})
    assert row['duels_lost']==3 and row['duels_won_percentage']==75
    assert row['passes_attempted']==53 and row['dribbles_successful']==3 and row['fouls_committed']==0
    empty=fixture_indicators({});assert all(value is None for value in empty.values())
    invalid=fixture_indicators({'api_football':{'duels':{'total':2,'won':8}}})
    assert invalid['duels_lost'] is None and invalid['duels_won_percentage'] is None


def test_spence_alias_requires_full_tokens_in_official_name_and_same_club():
    profile={'firstname':'Diop Tehuti','lastname':'Djed-Hotep Spence','name':'D. Spence'}
    assert match_strength(profile,'Spence Djed',same_club=True)==1
    assert match_strength(profile,'Spence Dylan',same_club=True)==0
    assert match_strength(profile,'Spence Djed',same_club=False)==0


def test_crosscheck_requires_current_publication_and_same_opponent():
    now=datetime(2026,11,17,tzinfo=timezone.utc)
    analysis={'team':'Lazio','next_match':{'home_team':'Lazio','away_team':'Napoli'},'lineup':{'starters':[]},'recent_lineup':{'starters':[]},'predictions':[{'player_id':8,'player':'Zaccagni Mattia','current_status':'injured','starter_probability':0}]}
    fixture={'home_team':'Lazio','away_team':'Napoli','teams':[{'team':'Lazio','starters':[{'player':'Zaccagni','source_details':{'news':{'status':'starter'}}}]}]}
    consensus={'generated_at':now.isoformat(),'stale':False,'fixtures':[fixture]}
    result=LineupCrosscheckService.compare(analysis,consensus,now)
    assert result['status']=='compared' and result['differences'][0]['current_status']=='injured'
    assert analysis['predictions'][0]['starter_probability']==0
    old={**consensus,'generated_at':(now-timedelta(days=1)).isoformat()}
    assert LineupCrosscheckService.compare(analysis,old,now)['status']=='outdated'
    analysis['next_match']['away_team']='Roma'
    assert LineupCrosscheckService.compare(analysis,consensus,now)['status']=='unavailable'


def test_aliases_cannot_fill_two_slots_in_same_lineup():
    candidates=[]
    for index in range(12):
        position='goalkeeper' if index==0 else 'defender' if index<5 else 'midfielder' if index<8 else 'forward'
        candidates.append({'player_id':index+1,'canonical_player_id':index+1,'player':str(index), 'position':position,'sample_size':10,'current_team_sample_size':10,'minutes_5':90,'starter_probability':90,'confidence':90,'current_status':'active'})
    duplicate={**candidates[1],'player_id':99,'canonical_player_id':2}
    candidates.insert(2,duplicate)
    lineup=ProbableLineupService._select_candidates(candidates,'4-3-3','minutes_5')
    identities=[r['canonical_player_id'] for r in lineup['starters']]
    assert len(identities)==len(set(identities))==11


def test_catalog_checkout_uses_admin_price_and_revision(monkeypatch):
    from unittest.mock import MagicMock
    from app.services.billing_service import BillingService
    monkeypatch.setattr(Settings,'get',classmethod(lambda cls:{'price_cents':899,'revision':3,'limits':dict(cls.DEFAULT_LIMITS)}))
    engine=MagicMock();connection=engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.mappings.return_value.first.return_value=None
    monkeypatch.setattr('app.services.billing_service.engine',engine)
    service=BillingService();service.enabled=True;service.origin='https://example.test'
    service._account_scope=Mock(return_value='test:acct_fixture')
    service._catalog_price=Mock(return_value='price_fixture')
    service._api=Mock(side_effect=[{'id':'cus_test'},{'id':'cs_test','url':'https://checkout.stripe.com/test','expires_at':9999999999}])
    service.checkout(BASIC)
    call=service._api.call_args_list[-1]
    data=call.args[2]
    assert data['line_items[0][price]']=='price_fixture'
    offer=service._catalog_price.call_args.args[1]
    assert offer['price_cents']==899 and offer['interval']=='month'
    assert offer['interval_count']==1
    assert data['subscription_data[metadata][price_cents]']=='899'
    assert '-3-' in call.args[3]


@pytest.mark.parametrize('price,caps',[(0,Settings.DEFAULT_LIMITS),(899,{'analysis':1}),(899,{**Settings.DEFAULT_LIMITS,'squad_create':-1})])
def test_admin_config_validation_runs_before_writes(price,caps):
    with pytest.raises(ValueError):Settings.update(price,caps,1,1)


def test_new_individual_form_metrics_use_observed_minutes_and_paired_duels():
    from form_snapshot_v3_test import model
    from form_algorithm_corrections_test import fixture,appearance,SEASON
    games=[fixture(i,i) for i in range(1,7)]
    rows=[appearance(g,position='M',duels_total=10,duels_won=6,dribbles_successful=3,fouls_committed=0,fouls_suffered=2) for g in games]
    rows[-1]['duels_total']=None
    row=model(games,rows).build(SEASON,window=3)[0]
    assert row['duels_won_percentage']==60
    assert row['metric_minutes']['duels_won_percentage']==180
    assert row['dribbles_successful_per90']==3 and row['fouls_committed_per90']==0

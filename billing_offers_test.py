"""Offline coverage for offer amounts, SDK responses and duplicate payments."""
import json
import os
import time
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs
import pytest
from fastapi import HTTPException
from app.services.billing_service import BillingService
from app.services.plan_settings_service import PlanSettingsService
from billing_regression_test import BASIC, configured, signed_event

CONFIG = dict(price_cents=299, revision=2, semiannual_discount_percent=30, annual_discount_percent=60)

@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(PlanSettingsService, 'get', classmethod(lambda cls: dict(CONFIG)))
    monkeypatch.setattr('stripe.RequestsClient.request', MagicMock(side_effect=AssertionError('Unexpected HTTP request')))

@pytest.mark.parametrize('base,semi,annual,expected', [(299,30,60,[299,1256,1435]),(899,30,60,[899,3776,4315]),(299,0,0,[299,1794,3588]),(1,30,60,[1,4,5])])
def test_offer_rounding(base,semi,annual,expected):
    offers=PlanSettingsService.offers(dict(price_cents=base,semiannual_discount_percent=semi,annual_discount_percent=annual))
    assert [r['price_cents'] for r in offers]==expected
    assert [(r['interval'],r['interval_count']) for r in offers]==[('month',1),('month',6),('year',1)]

def test_zero_total_rejected():
    with pytest.raises(ValueError):
        PlanSettingsService.offers(dict(price_cents=1,semiannual_discount_percent=99,annual_discount_percent=99))

@pytest.mark.parametrize('mode,key,origin,enabled', [('test','sk_test_fake','http://127.0.0.1:8000',True),('test','pk_test_fake','https://app.example',False),('test','sk_live_fake','https://app.example',False),('live','sk_test_fake','https://app.example',False),('live','sk_live_fake','http://localhost:8000',False),('live','sk_live_fake','https://app.example',True),('test','sk_test_fake','http://app.example',False),('test','sk_test_fake','https://app.example/path',False)])
def test_environment(mode,key,origin,enabled):
    with configured(),patch.dict(os.environ,dict(BILLING_MODE=mode,STRIPE_SECRET_KEY=key,BILLING_PUBLIC_URL=origin)):
        assert BillingService().enabled is enabled

def test_sdk_response_and_idempotency():
    with configured(),patch('stripe.RequestsClient.request',return_value=(b'{"id":"cs_fake"}',200,{})) as transport:
        assert BillingService()._api('POST','checkout/sessions',{'line_items[0][price]':'price_fake'},'unique-session')=={'id':'cs_fake'}
    args=transport.call_args.args
    assert args[0]=='post'
    assert args[2]['Idempotency-Key']=='unique-session'
    assert parse_qs(args[3])=={'line_items[0][price]':['price_fake']}

def test_provider_errors_sanitized():
    with configured(),patch('stripe.RequestsClient.request',return_value=(b'{"error":{"message":"private-provider-error"}}',400,{})):
        with pytest.raises(HTTPException) as error:BillingService()._api('POST','customers')
    assert error.value.status_code==502
    assert 'private-provider-error' not in error.value.detail

def checkout_context(status='open'):
    engine=MagicMock()
    conn=engine.begin.return_value.__enter__.return_value
    conn.execute.return_value.mappings.return_value.first.return_value=dict(customer_id='cus_fake',provider_scope='test:acct_fake',checkout_session_id='cs_old',checkout_plan_revision=1,checkout_offer_code='monthly')
    calls=[]
    def provider(method,path,data=None,idempotency=None,**kwargs):
        calls.append((method,path,data,{**kwargs,"idempotency":idempotency}))
        if path=='subscriptions':return {'data':[]}
        if path=='checkout/sessions/cs_old':return dict(status=status,url='https://checkout.stripe.com/old',expires_at=int(time.time())+900)
        if path.endswith('/expire'):return {'status':'expired'}
        if path=='checkout/sessions':return dict(id='cs_new',url='https://checkout.stripe.com/new',expires_at=int(time.time())+900)
        raise AssertionError(path)
    return engine,provider,calls

@pytest.mark.parametrize('code,amount,interval,count',[('monthly',299,'month',1),('semiannual',1256,'month',6),('annual',1435,'year',1)])
def test_duration_expires_previous_payment_link(code,amount,interval,count):
    engine,provider,calls=checkout_context()
    with configured(),patch('app.services.billing_service.engine',engine),patch.object(BillingService,'_account_scope',return_value='test:acct_fake'),patch.object(BillingService,'_api',side_effect=provider),patch.object(BillingService,'_catalog_price',return_value='price_server') as catalog:
        assert BillingService().checkout(BASIC,code)['url'].endswith('/new')
    offer=catalog.call_args.args[1]
    assert (offer['price_cents'],offer['interval'],offer['interval_count'])==(amount,interval,count)
    expire=next(i for i,c in enumerate(calls) if c[1].endswith('/expire'))
    create=next(i for i,c in enumerate(calls) if c[1]=='checkout/sessions')
    assert expire<create
    assert calls[create][2]['subscription_data[metadata][price_cents]']==str(amount)
    assert calls[create][2]['line_items[0][price]']=='price_server'
    assert code in calls[create][3]['idempotency']

def test_completed_checkout_blocks_duplicate():
    engine,provider,calls=checkout_context('complete')
    with configured(),patch('app.services.billing_service.engine',engine),patch.object(BillingService,'_account_scope',return_value='test:acct_fake'),patch.object(BillingService,'_api',side_effect=provider):
        with pytest.raises(HTTPException) as error:BillingService().checkout(BASIC,'annual')
    assert error.value.status_code==409
    assert all(c[0]=='GET' for c in calls)

@pytest.mark.parametrize('code',['free','','ANNUAL'])
def test_invalid_offer_does_not_reach_stripe(code):
    with configured(),patch.object(BillingService,'_api') as provider:
        with pytest.raises(HTTPException) as error:BillingService().checkout(BASIC,code)
        assert error.value.status_code==400
        provider.assert_not_called()

@pytest.mark.parametrize('status,paid,expected',[('active',True,'active'),('active',False,'payment_pending'),('trialing',False,'payment_pending'),('past_due',False,'past_due'),('canceled',True,'canceled')])
def test_paid_subscription_required(status,paid,expected):
    engine=MagicMock()
    conn=engine.begin.return_value.__enter__.return_value
    conn.execute.return_value.mappings.return_value.first.return_value={'user_id':901,'provider_scope':'test:acct_fake'}
    conn.execute.return_value.first.return_value=None
    provider={'data':[dict(id='sub_fake',created=1,status=status,metadata={'user_id':'901'},latest_invoice={'status':'paid' if paid else 'open'},items={'data':[{'price':{'id':'price_placeholder'},'current_period_end':int(time.time())+900}]})]}
    with configured(),patch('app.services.billing_service.engine',engine),patch.object(BillingService,'_account_scope',return_value='test:acct_fake'),patch.object(BillingService,'_api',return_value=provider):
        assert BillingService().webhook(*signed_event())['received']
    update=next(c.args[1] for c in conn.execute.call_args_list if 'UPDATE billing_customers' in str(c.args[0]))
    assert update['status']==expected

def test_wrong_event_environment_rejected():
    raw,_=signed_event()
    event=json.loads(raw);event['livemode']=True
    with configured(),patch('stripe.Webhook.construct_event'),patch('app.services.billing_service.engine') as engine:
        with pytest.raises(HTTPException) as error:BillingService().webhook(json.dumps(event).encode(),'signed')
        assert error.value.status_code==400
        engine.begin.assert_not_called()

def test_unregistered_price_rejected():
    item={'price':dict(id='price_unknown',unit_amount=1435,currency='eur',recurring={'interval':'year','interval_count':1})}
    subscription={'metadata':dict(plan='premium',offer_code='annual',price_cents='1435')}
    conn=MagicMock();conn.execute.return_value.first.return_value=None
    with configured():
        assert not BillingService()._eligible_item(subscription,item,conn,'test:acct_fake')
        conn.execute.return_value.first.return_value=(1,)
        assert BillingService()._eligible_item(subscription,item,conn,'test:acct_fake')

def test_canceled_customer_can_subscribe_again():
    engine,original,calls=checkout_context('complete')
    def provider(method,path,data=None,idempotency=None,**kwargs):
        if path=='subscriptions':return {'data':[{'id':'sub_old','status':'canceled'}]}
        if path=='checkout/sessions/cs_old':return {'status':'complete','subscription':'sub_old'}
        return original(method,path,data,idempotency,**kwargs)
    with configured(),patch('app.services.billing_service.engine',engine),patch.object(BillingService,'_account_scope',return_value='test:acct_fake'),patch.object(BillingService,'_api',side_effect=provider),patch.object(BillingService,'_catalog_price',return_value='price_server'):
        assert BillingService().checkout(BASIC,'annual')['url'].endswith('/new')
    assert any(c[1]=='checkout/sessions' for c in calls)

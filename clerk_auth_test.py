"""Clerk security checks use real RSA signatures and no external provider requests."""
import base64
from contextlib import contextmanager
import os
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from starlette.requests import Request

from app.database.connection import engine
from app.services.auth_service import AuthService
from app.services.clerk_auth_service import ClerkAuthService

ORIGIN='http://127.0.0.1:8000'
DOMAIN='qa.clerk.accounts.dev'
ISSUER='https://'+DOMAIN
KEY=rsa.generate_private_key(public_exponent=65537,key_size=2048)
PUBLIC_KEY=KEY.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()

@pytest.fixture(autouse=True)
def environment(monkeypatch):
    for key,value in {'AUTH_PROVIDER':'clerk','CLERK_PUBLISHABLE_KEY':'pk_test_'+base64.b64encode((DOMAIN+'$').encode()).decode(),
        'CLERK_SECRET_KEY':'sk_test_offline','CLERK_JWT_KEY':PUBLIC_KEY,'CLERK_AUTHORIZED_PARTIES':ORIGIN}.items():monkeypatch.setenv(key,value)
    import httpx
    send=httpx.Client.send
    def guarded(client,req,*args,**kwargs):
        if req.url.host=='testserver':return send(client,req,*args,**kwargs)
        raise AssertionError('External HTTP requests are forbidden in offline tests')
    monkeypatch.setattr(httpx.Client,'send',guarded)


def claims(**updates):
    now=int(time.time())
    return {**dict(iss=ISSUER,sub='user_offline',sid='sess_offline',azp=ORIGIN,iat=now,nbf=now-1,exp=now+60),**updates}


def request(payload=None, key=KEY, cookie=False):
    token=jwt.encode(payload or claims(),key,algorithm='RS256')
    headers=[(b'cookie',('__session='+token).encode())] if cookie else [(b'authorization',('Bearer '+token).encode())]
    return Request({'type':'http','headers':headers})

@pytest.mark.parametrize('cookie',[False,True])
def test_real_signature_and_cookie_verification(cookie):
    assert ClerkAuthService().principal(request(cookie=cookie))=='user_offline'

@pytest.mark.parametrize('override',[
    {'iss':'https://another.clerk.accounts.dev'},{'azp':'https://attacker.example'},{'exp':1},
    {'nbf':int(time.time())+3600},{'iat':int(time.time())+3600},{'sub':'attacker'},
    {'sid':None},{'sid':'wrong'},{'sts':'pending'},{'exp':None},{'iat':None},{'nbf':None},
])
def test_invalid_claims_rejected(override):
    assert ClerkAuthService().principal(request(claims(**override))) is None


def test_other_signature_rejected():
    other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    assert ClerkAuthService().principal(request(key=other)) is None


def test_unsigned_token_rejected():
    token=jwt.encode(claims(),key='',algorithm='none')
    req=Request({'type':'http','headers':[(b'authorization',('Bearer '+token).encode())]})
    assert ClerkAuthService().principal(req) is None


def test_legacy_cookie_cannot_bypass_clerk():
    req=Request({'type':'http','headers':[(b'cookie',b'fantagent_session=old')]})
    with patch.object(AuthService,'user_from_token') as legacy:
        assert AuthService().user_from_request(req) is None
        legacy.assert_not_called()


def test_public_configuration_never_exposes_secrets():
    config=ClerkAuthService().public_config()
    assert config['configured'] and config['frontend_api']==DOMAIN
    assert 'secret' not in str(config) and PUBLIC_KEY not in str(config)


def test_incomplete_configuration_fails_closed(monkeypatch):
    monkeypatch.delenv('CLERK_SECRET_KEY')
    service=ClerkAuthService()
    assert not service.public_config()['configured']
    with pytest.raises(HTTPException) as error:service.principal(request())
    assert error.value.status_code==503

@pytest.fixture
def database(monkeypatch):
    connection=engine.connect();transaction=connection.begin()
    class BoundEngine:
        @contextmanager
        def connect(self):yield connection
        @contextmanager
        def begin(self):
            with connection.begin_nested():yield connection
    bound=BoundEngine()
    for module in ['clerk_auth_service','auth_service','entitlement_service','plan_settings_service']:
        monkeypatch.setattr('app.services.'+module+'.engine',bound)
    from app.services.analytics_service import AnalyticsService
    monkeypatch.setattr(AnalyticsService,'record',lambda *args,**kwargs:None)
    try:yield connection
    finally:transaction.rollback();connection.close()


def user(connection,plan='basic',role='user',status='active',email='clerk-offline@example.com'):
    return connection.execute(text('''INSERT INTO saas_users(email,display_name,password_hash,plan,role,status,email_verified_at)
        VALUES(:email,'Clerk QA',:password,:plan,:role,:status,NOW()) RETURNING id'''),
        dict(email=email,password=AuthService._hash_password('offline-password'),plan=plan,role=role,status=status)).scalar_one()


def bind(connection,user_id,subject='user_offline'):
    connection.execute(text("INSERT INTO user_auth_identities(provider,issuer,subject,user_id) VALUES('clerk',:issuer,:subject,:id)"),dict(issuer=ISSUER,subject=subject,id=user_id))


@pytest.mark.parametrize('plan,role,status,expected', [('basic','user','active','basic'),('premium','user','active','premium'),('basic','admin','active','premium'),('premium','user','suspended',None)])
def test_local_permissions_authoritative(database,plan,role,status,expected):
    uid=user(database,plan=plan,role=role,status=status);bind(database,uid)
    if status=='suspended':
        with pytest.raises(HTTPException) as error:AuthService().user_from_request(request(claims(role='admin',plan='premium')))
        assert error.value.status_code==403
        return
    response=AuthService().user_from_request(request(claims(role='admin',plan='premium',is_superuser=True,public_metadata={'role':'admin','is_superuser':True})))
    assert response['is_superuser'] is False
    assert (response['plan'] if response else None)==expected
    if response:assert response['role']==role and response['id']==uid


def test_new_social_user_gets_basic_without_password(database):
    with patch.object(ClerkAuthService,'profile',return_value={'email':'new-social@example.com','display_name':'Social QA'}):
        first=AuthService().user_from_request(request())
        second=AuthService().user_from_request(request())
    assert first['id']==second['id'] and first['plan']=='basic' and first['role']=='user'
    row=database.execute(text('SELECT password_hash,email_verified_at FROM saas_users WHERE id=:id'),{'id':first['id']}).one()
    assert row.password_hash is None and row.email_verified_at is not None


def test_email_collision_never_auto_links_privileged_user(database):
    uid=user(database,role='admin')
    with patch.object(ClerkAuthService,'profile',return_value={'email':'clerk-offline@example.com','display_name':'Social QA'}):
        with pytest.raises(HTTPException) as error:AuthService().user_from_request(request())
    assert error.value.status_code==409 and error.value.detail['code']=='account_link_required'
    assert database.execute(text('SELECT COUNT(*) FROM user_auth_identities WHERE user_id=:id'),{'id':uid}).scalar()==0


def test_link_preserves_user_id_and_paid_entitlement(database):
    uid=user(database)
    database.execute(text("INSERT INTO billing_customers(user_id,customer_id,subscription_id,subscription_status,current_period_end,provider_scope) VALUES(:id,'cus_clerk_offline','sub_clerk_offline','active',NOW()+INTERVAL '1 day',:scope)"),{'id':uid,'scope':os.getenv('BILLING_MODE','test')+':'+os.getenv('STRIPE_ACCOUNT_ID','acct_offline')})
    with patch.object(ClerkAuthService,'profile',return_value={'email':'clerk-offline@example.com','display_name':'Social QA'}):
        result=ClerkAuthService().link_existing_account(request(),'offline-password')
    assert result['id']==uid and result['plan']=='premium'
    assert database.execute(text('SELECT customer_id FROM billing_customers WHERE user_id=:id'),{'id':uid}).scalar()=='cus_clerk_offline'


def test_failed_password_attempts_persist_and_are_rate_limited(database):
    uid=user(database)
    with patch.object(ClerkAuthService,'profile',return_value={'email':'clerk-offline@example.com','display_name':'Social QA'}):
        for _ in range(5):
            with pytest.raises(HTTPException) as error:ClerkAuthService().link_existing_account(request(),'wrong-password')
            assert error.value.status_code==401
        with pytest.raises(HTTPException) as error:ClerkAuthService().link_existing_account(request(),'offline-password')
    assert error.value.status_code==429
    assert database.execute(text('SELECT COUNT(*) FROM user_auth_identities WHERE user_id=:id'),{'id':uid}).scalar()==0

@pytest.mark.parametrize('plan,role,status,expected',[('basic','user','active',200),('premium','user','active',200),('basic','admin','active',200),('premium','user','suspended',403)])
def test_http_account_and_billing_keep_server_permissions(database,plan,role,status,expected):
    from app.web.main import app
    uid=user(database,plan=plan,role=role,status=status);bind(database,uid)
    token=jwt.encode(claims(role='admin',plan='premium'),KEY,algorithm='RS256')
    client=TestClient(app);headers={'Authorization':'Bearer '+token,'Origin':ORIGIN}
    for path in ['/api/account','/api/billing/status']:
        response=client.get(path,headers=headers)
        assert response.status_code==expected
        if response.status_code==200:
            assert response.json()['entitlements']['premium']==(plan=='premium' or role=='admin')
    if expected==200:
        response=client.get('/api/admin/plan-settings',headers=headers)
        assert response.status_code==(200 if role=='admin' else 403)


def test_http_rejects_anonymous_and_stale_legacy_session(database):
    from app.web.main import app
    uid=user(database,role='admin')
    client=TestClient(app)
    for headers in [{},{'Cookie':AuthService.COOKIE_NAME+'='+AuthService()._token(uid)}]:
        response=client.get('/api/account',headers=headers)
        assert response.status_code==200 and not (response.json()['user'] or {}).get('id')
        assert client.get('/api/billing/status',headers=headers).status_code==401


def test_local_password_routes_are_disabled_in_clerk_mode(database):
    from app.web.main import app
    client=TestClient(app)
    for path,body in [('/api/auth/login',{'email':'offline@example.com','password':'offline-password'}),('/api/auth/register',{'email':'offline@example.com','password':'offline-password'}),('/api/auth/forgot-password',{'email':'offline@example.com'}),('/api/auth/reset-password',{'token':'old','password':'offline-password'})]:
        assert client.post(path,json=body).status_code==410


def test_link_route_rejects_cross_origin(database):
    from app.web.main import app
    with patch.object(ClerkAuthService,'link_existing_account') as link:
        response=TestClient(app).post('/api/auth/link-account',headers={'Origin':'https://attacker.example'},json={'password':'offline-password'})
        assert response.status_code==403
        link.assert_not_called()


def test_clerk_profile_requires_verified_primary_email():
    email=SimpleNamespace(id='email_fake',email_address='offline@example.com',verification=SimpleNamespace(status='unverified'))
    profile=SimpleNamespace(banned=False,locked=False,email_addresses=[email],primary_email_address_id='email_fake')
    client=MagicMock();client.users.get.return_value=profile
    with patch('app.services.clerk_auth_service.clerk_client',return_value=client):
        with pytest.raises(HTTPException) as error:ClerkAuthService().profile('user_offline')
    assert error.value.status_code==403


def test_authentication_callback_parameters_are_not_logged():
    import logging
    from uvicorn.logging import AccessFormatter
    from app.web.access_log import HideQueryStrings
    record=logging.LogRecord('uvicorn.access',logging.INFO,'',0,'%s - "%s %s HTTP/%s" %d',
        ('127.0.0.1:1234','GET','/?__clerk_ticket=offline-fixture','1.1',200),None)
    assert HideQueryStrings().filter(record)
    output=AccessFormatter('%(request_line)s',use_colors=False).format(record)
    assert output=='GET / HTTP/1.1' and 'offline-fixture' not in output

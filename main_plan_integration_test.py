"""Real app ASGI integration; no lifecycle, network or persisted user quota writes."""
import asyncio
import json
from unittest.mock import patch
from urllib.parse import urlsplit, unquote
import pytest
from fastapi import HTTPException
from app.web import main
from app.services.entitlement_service import EntitlementService as E

BASIC={"id":901,"role":"user","plan":"basic","status":"active"}
PREMIUM={**BASIC,"plan":"premium"}
ROWS=[{"player_id":i,"player":f"Player {i}","role":"forward" if i%2 else "defender",
       "position":"F" if i%2 else "D","minutes":i,"form_score":i} for i in range(1,21)]


async def exchange(url, user=BASIC, method="GET"):
    parts=urlsplit(url);messages=[];delivered=False
    async def receive():
        nonlocal delivered
        if not delivered:
            delivered=True
            return {"type":"http.request","body":b"","more_body":False}
        await asyncio.Event().wait()
    async def send(message):messages.append(message)
    scope={"type":"http","asgi":{"version":"3.0","spec_version":"2.4"},
           "http_version":"1.1","scheme":"http","method":method,"path":unquote(parts.path),
           "raw_path":parts.path.encode(),"query_string":parts.query.encode(),
           "headers":[(b"authorization",b"Bearer isolated-test")] if user else [],"server":("test",80),"client":("127.0.0.1",1234)}
    with patch.object(main.AuthService,"user_from_request",return_value=user),patch.object(main.AnalyticsService,"record"):
        await main.app(scope,receive,send)
    status=next(m["status"] for m in messages if m["type"]=="http.response.start")
    body=b"".join(m.get("body",b"") for m in messages if m["type"]=="http.response.body")
    try:return status,json.loads(body)
    except ValueError:return status,body.decode()


def request(*args,**kwargs):return asyncio.run(exchange(*args,**kwargs))


@pytest.mark.parametrize("endpoint",["/api/player-form","/api/player-form/serie-a"])
def test_basic_identity_cap_survives_query_variations_and_mode(endpoint):
    with patch.object(main.DerivedResultService,"get_or_compute",return_value=ROWS),patch.object(main,"_canonical_form_rows",return_value=ROWS):
        exposed=set()
        for query in ["page=1","page=2","page=1&role=forward","page=1&sort_by=minutes&order=desc","page=1&window=3"]:
            status,data=request(endpoint+"?"+query)
            assert status==200,data
            exposed.update(r["player_id"] for r in data["rows"])
            assert data["total"]<=7 and data["entitlement"]["limit"]==7
        assert exposed==set(range(1,8))
        assert len(ROWS)==20 and not any("entitlement" in r for r in ROWS)


def test_premium_gets_complete_form():
    with patch.object(main.DerivedResultService,"get_or_compute",return_value=ROWS):
        status,data=request('/api/player-form?page=1',PREMIUM)
    assert status==200 and data["total"]==20


def test_analysis_cached_hits_still_reserve_and_exhaust_quota():
    calls=[];canonical={"lineup":{"starters":[]}}
    def consume(user):
        calls.append(user["id"])
        if len(calls)>3:raise HTTPException(403,E.paywall("analysis"))
        return {"used":len(calls),"remaining":3-len(calls),"limit":3}
    with patch.object(E,"consume_analysis",side_effect=consume),patch.object(main.DerivedResultService,"get_or_compute",return_value=canonical) as cache:
        assert [request('/api/teams/Inter/analysis')[0] for _ in range(4)]==[200,200,200,403]
        assert cache.call_count==3
    assert "entitlement_usage" not in canonical


def test_failed_analysis_refunds_once():
    usage={"user_id":901,"used":1,"remaining":2,"feature":"analysis","day":"2026-11-17"}
    with patch.object(E,"consume_analysis",return_value=usage),patch.object(E,"refund_analysis") as refund,patch.object(main.DerivedResultService,"get_or_compute",side_effect=ValueError("missing team")):
        assert request('/api/teams/Missing/analysis')[0]==400
        refund.assert_called_once_with(BASIC,usage)


def test_deals_preview_and_forecast_guard():
    canonical={"rows":[{"external_player_id":i} for i in range(1,21)]}
    with patch.object(main,"_canonical_deals",return_value=canonical),patch.object(main.FantacalcioService,"forecast",return_value={}) as forecast:
        status,data=request('/api/fantacalcio/deals?limit=1000')
        assert status==200 and len(data["rows"])==7 and data["entitlement"]["locked"]
        assert request('/api/fantacalcio/forecast/8')[0]==403
        forecast.assert_not_called()
        assert request('/api/fantacalcio/forecast/7')[0]==200
    assert len(canonical["rows"])==20


def test_probable_only_one_fixture_and_refresh_not_allowed():
    payload={"fixtures":[{"fixture":str(i)} for i in range(4)]}
    with patch.object(main.ProbableLineupConsensusService,"get_cached",return_value=payload),patch.object(main.ProbableLineupConsensusService,"refresh") as refresh:
        status,data=request('/api/probable-lineups')
        assert status==200 and len(data["fixtures"])==1
        assert request('/api/probable-lineups?refresh=true')[0]==403
        refresh.assert_not_called()
    assert len(payload["fixtures"])==4


def test_upgrade_page_and_authenticated_billing_write_reachable():
    assert request('/premium',None)[0]==200
    with patch('app.web.billing_routes.require_same_origin',side_effect=HTTPException(503,"Not configured")):
        assert request('/api/billing/checkout',BASIC,'POST')[0]==503
    assert request('/api/billing/checkout',None,'POST')[0]==401
    with patch('app.services.saved_fantasy_squad_service.SavedFantasySquadService.list',return_value=[]):
        assert request('/api/fantacalcio/squad/saved',BASIC)[0]==200


@pytest.fixture(autouse=True)
def default_plan_configuration(monkeypatch):
    from app.services.plan_settings_service import PlanSettingsService
    monkeypatch.setattr(PlanSettingsService,'get',classmethod(lambda cls: {'price_cents':899,'revision':1,'currency':'EUR','interval':'month','limits':dict(cls.DEFAULT_LIMITS)}))

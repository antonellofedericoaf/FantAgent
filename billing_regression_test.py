"""Offline billing security tests: no provider calls or persisted database changes."""
import asyncio
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from app.services.auth_service import AuthService
from app.services.billing_service import BillingService
from app.services.entitlement_service import EntitlementService as E
from app.web.billing_routes import router

BASIC = {"id": 901, "role": "user", "plan": "basic", "status": "active"}
PREMIUM = {**BASIC, "plan": "premium"}
ADMIN = {**BASIC, "role": "admin"}


@pytest.mark.parametrize("user,expected", [(BASIC, False), (PREMIUM, True), (ADMIN, True),
    ({**PREMIUM, "status": "suspended"}, False), (None, False)])
def test_roles(user, expected):
    assert E.is_premium(user) is expected


def test_preview_preserves_cache_and_stable_identity():
    full = {"rows": [{"id": i} for i in range(20)]}
    preview = E.preview(BASIC, full, "player_form")
    assert [r["id"] for r in preview["rows"]] == list(range(7))
    assert len(full["rows"]) == 20
    preview["rows"][0]["id"] = -1
    assert full["rows"][0]["id"] == 0
    E.require_preview_identity(BASIC, full["rows"], 6, "player_form", "id")
    with pytest.raises(HTTPException) as exc:
        E.require_preview_identity(BASIC, full["rows"], 7, "player_form", "id")
    assert exc.value.status_code == 403
    assert len(E.preview(PREMIUM, full, "player_form")["rows"]) == 20


@pytest.mark.parametrize("feature,key,count", [("deals", "rows", 7), ("probable_lineups", "fixtures", 1)])
def test_other_previews(feature, key, count):
    assert len(E.preview(BASIC, {key: list(range(20))}, feature, key)[key]) == count


def test_quota_exhaustion_and_premium_bypass():
    mock = MagicMock()
    connection = mock.begin.return_value.__enter__.return_value
    connection.execute.return_value.scalar.return_value = None
    with patch("app.services.entitlement_service.engine", mock):
        with pytest.raises(HTTPException) as exc:
            E.consume_analysis(BASIC)
        assert exc.value.status_code == 403
        mock.reset_mock()
        assert E.consume_analysis(PREMIUM) is None
        mock.begin.assert_not_called()


def configured():
    return patch.dict(os.environ, {"STRIPE_SECRET_KEY": "sk_test_placeholder",
        "STRIPE_PRICE_ID": "price_placeholder", "BILLING_PUBLIC_URL": "https://fantagent.example",
        "STRIPE_WEBHOOK_SECRET": "whsec_placeholder", "AUTH_SECRET": "offline-placeholder",
        "BILLING_MODE": "test", "STRIPE_ACCOUNT_ID": "acct_fake", "AUTH_PROVIDER": "local"})


def test_webhook_rejects_invalid_expired_and_wrong_signatures():
    with configured(), patch("app.services.billing_service.requests.request") as network:
        for sig in ["", "t=no,v1=x", "t=1,v1=x", "t=" + str(int(time.time())) + ",v1=x"]:
            with pytest.raises(HTTPException) as exc:
                BillingService().webhook(b"{}", sig)
            assert exc.value.status_code == 400
        network.assert_not_called()


def signed_event():
    raw = json.dumps({"id": "evt_fake", "type": "customer.subscription.updated",
                      "livemode": False, "data": {"object": {"customer": "cus_fake"}}}).encode()
    timestamp = str(int(time.time()))
    sig = hmac.new(b"whsec_placeholder", timestamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
    return raw, f"t={timestamp},v1={sig}"


def test_duplicate_event_does_not_call_provider():
    mock = MagicMock()
    conn = mock.begin.return_value.__enter__.return_value
    conn.execute.return_value.mappings.return_value.first.return_value = {"user_id": 901}
    conn.execute.return_value.first.return_value = (1,)
    with configured(), patch("app.services.billing_service.engine", mock), \
         patch("app.services.billing_service.requests.request") as network:
        assert BillingService().webhook(*signed_event()) == {"received": True}
        network.assert_not_called()


def test_get_provider_arguments_are_query_parameters():
    from urllib.parse import parse_qs, urlparse
    with configured(), patch("stripe.RequestsClient.request", return_value=(b'{"data": []}', 200, {})) as network:
        assert BillingService()._api("GET", "subscriptions", {"customer": "cus_fake"}) == {"data": []}
        assert network.call_args.args[0] == "get"
        assert parse_qs(urlparse(network.call_args.args[1]).query) == {"customer": ["cus_fake"]}
        assert network.call_args.args[3] is None


@pytest.mark.parametrize("state,period,premium", [
    ("active", 86400, True), ("trialing", 86400, False),
    ("canceled", 86400, False), ("past_due", 86400, False), ("active", -86400, False)])
def test_webhook_reconciles_authoritative_state(state, period, premium):
    mock = MagicMock()
    conn = mock.begin.return_value.__enter__.return_value
    conn.execute.return_value.mappings.return_value.first.return_value = {"user_id": 901}
    conn.execute.return_value.first.return_value = None
    provider = {"data": [{"id": "sub_fake", "status": state, "created": 1, "cancel_at_period_end": True,
        "latest_invoice": {"status": "paid"}, "metadata": {"user_id": "901"}, "items": {"data": [{"price": {"id": "price_placeholder"},
        "current_period_end": int(time.time()) + period}]}}]}
    with configured(), patch("app.services.billing_service.engine", mock), \
         patch.object(BillingService, "_api", return_value=provider), \
         patch.object(BillingService, "_account_scope", return_value="test:acct_fake"):
        assert BillingService().webhook(*signed_event())["received"]
    update = next(c.args[1] for c in conn.execute.call_args_list if "UPDATE billing_customers" in str(c.args[0]))
    assert (update["status"] in {"active", "trialing"} and update["period_end"] > time.time()) == premium


async def http_request(path, method="GET", origin=None):
    app = FastAPI()
    app.include_router(router)
    messages = []
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}
    async def send(message):
        messages.append(message)
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
             "path": path, "raw_path": path.encode(), "method": method, "scheme": "https",
             "query_string": b"", "root_path": "",
             "headers": [(b"origin", origin.encode())] if origin else [],
             "server": ("fantagent.example", 443), "client": ("offline", 1)}
    await app(scope, receive, send)
    return next(m["status"] for m in messages if m["type"] == "http.response.start")


@pytest.mark.parametrize("user,expected", [(None, 401), (BASIC, 200), (PREMIUM, 200), (ADMIN, 200)])
def test_router_authentication(user, expected):
    with configured(), patch.object(AuthService, "user_from_token", return_value=user), \
         patch.object(E, "account", return_value={"plan": "test"}):
        assert asyncio.run(http_request("/api/account/entitlements")) == expected


def test_checkout_requires_same_origin():
    with configured(), patch.object(AuthService, "user_from_token", return_value=BASIC), \
         patch("app.services.billing_service.requests.request") as network:
        assert asyncio.run(http_request("/api/billing/checkout", "POST", "https://attacker.example")) == 403
        network.assert_not_called()


def test_suspended_signed_session_rejected():
    mock = MagicMock()
    row = {**PREMIUM, "created_at": datetime.now(timezone.utc), "status": "suspended"}
    mock.begin.return_value.__enter__.return_value.execute.return_value.mappings.return_value.first.return_value = row
    with configured(), patch("app.services.auth_service.engine", mock), patch.object(E, "effective_plan") as resolve:
        auth = AuthService()
        assert auth.user_from_token(auth._token(901)) is None
        resolve.assert_not_called()

@pytest.mark.parametrize("active", [False, True])
def test_checkout_reuses_open_session_or_blocks_existing_subscription(active):
    mock = MagicMock()
    row = {"user_id": 901, "customer_id": "cus_fake", "subscription_status": None,
           "checkout_session_id": "cs_fake", "checkout_plan_revision":1,"checkout_session_url": "https://checkout.stripe.com/c/test",
           "checkout_expires_at": int(time.time()) + 1000}
    mock.begin.return_value.__enter__.return_value.execute.return_value.mappings.return_value.first.return_value = row
    subscriptions = {"data": [{"status": "active"}] if active else []}
    def response(method, path, data=None, **kwargs):
        if path == "subscriptions":
            return subscriptions
        assert path == "checkout/sessions/cs_fake"
        return {"status": "open", "expires_at": row["checkout_expires_at"], "url": row["checkout_session_url"]}
    with configured(), patch("app.services.billing_service.engine", mock), \
         patch.object(BillingService, "_account_scope", return_value="test:acct_fake"), \
         patch.object(BillingService, "_api", side_effect=response) as provider:
        if active:
            with pytest.raises(HTTPException) as exc:
                BillingService().checkout(BASIC)
            assert exc.value.status_code == 409
        else:
            assert BillingService().checkout(BASIC)["url"] == row["checkout_session_url"]
        assert provider.call_count == (1 if active else 2)
        assert provider.call_args_list[0].args[0] == "GET"


def test_effective_plan_revoked_when_billing_period_ends():
    mock = MagicMock()
    mock.connect.return_value.__enter__.return_value.execute.return_value.first.return_value = None
    with patch("app.services.entitlement_service.engine", mock):
        assert E.effective_plan(BASIC) == "basic"
        mock.connect.return_value.__enter__.return_value.execute.return_value.first.return_value = (1,)
        assert E.effective_plan(BASIC) == "premium"


@pytest.fixture(autouse=True)
def default_plan_configuration(monkeypatch):
    from app.services.plan_settings_service import PlanSettingsService
    monkeypatch.setattr(PlanSettingsService,'get',classmethod(lambda cls: {'price_cents':899,'revision':1,'currency':'EUR','interval':'month','limits':dict(cls.DEFAULT_LIMITS)}))


@pytest.fixture(autouse=True)
def forbid_unmocked_provider_requests(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Offline tests must not contact Stripe")
    monkeypatch.setattr("stripe.RequestsClient.request", forbidden)

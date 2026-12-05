"""Stripe subscription checkout. No credentials or provider error bodies leave this service."""
import hashlib
import json
import os
import time
from urllib.parse import urlparse

import requests
import stripe
from fastapi import HTTPException
from sqlalchemy import text

from app.database.connection import engine
from app.services.entitlement_service import EntitlementService
from app.services.plan_settings_service import PlanSettingsService


class BillingService:
    API_VERSION = "2026-10-28.endive"

    def __init__(self):
        self.key = os.getenv("STRIPE_SECRET_KEY", "")
        self.price = os.getenv("STRIPE_PRICE_ID", "")
        self.origin = os.getenv("BILLING_PUBLIC_URL", "").rstrip("/")
        self.mode = os.getenv("BILLING_MODE", "test")
        self.webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
        self.expected_account = os.getenv("STRIPE_ACCOUNT_ID", "")
        parsed = urlparse(self.origin)
        valid_origin = bool(parsed.netloc and parsed.path in {"", "/"} and not parsed.query
                            and not parsed.fragment and not parsed.username and not parsed.password)
        local_test = self.mode == "test" and parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        valid_key = self.key.startswith(("sk_test_", "rk_test_")) if self.mode == "test" else self.mode == "live" and self.key.startswith(("sk_live_", "rk_live_"))
        self.enabled = bool(valid_key and self.webhook_secret and valid_origin and (parsed.scheme == "https" or local_test))
        self.client = stripe.StripeClient(self.key, stripe_version=self.API_VERSION,
            max_network_retries=2, http_client=stripe.RequestsClient(timeout=20)) if self.key else None

    def _api(self, method, path, data=None, idempotency=None):
        if not self.enabled:
            raise HTTPException(503, "Abbonamenti non ancora configurati.")
        options = {"idempotency_key": idempotency} if idempotency else {}
        try:
            result = self.client.raw_request(method.lower(), "/v1/" + path, **(data or {}), **options)
            return result.data if isinstance(result, stripe.StripeResponse) else result
        except (stripe.StripeError, requests.RequestException, ValueError):
            raise HTTPException(502, "Servizio pagamenti temporaneamente non disponibile.") from None

    def _account_scope(self):
        if getattr(self, "_provider_scope", None):
            return self._provider_scope
        account = self._api("GET", "account")["id"]
        if self.expected_account and account != self.expected_account:
            raise HTTPException(503, "La chiave Stripe non appartiene all’account configurato.")
        self._provider_scope = self.mode + ":" + account
        return self._provider_scope

    def _catalog_price(self, connection, offer):
        scope = self._account_scope()
        params = {"scope": scope, "code": offer["code"], "amount": offer["price_cents"],
                  "interval": offer["interval"], "count": offer["interval_count"]}
        query = text("""SELECT price_id FROM billing_stripe_prices WHERE provider_scope=:scope AND offer_code=:code
            AND price_cents=:amount AND currency='eur' AND interval_unit=:interval AND interval_count=:count""")
        found = connection.execute(query, params).scalar()
        if found:
            return found
        connection.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,0))"), {"scope": "billing-catalog:" + scope})
        found = connection.execute(query, params).scalar()
        if found:
            return found
        product = connection.execute(text("SELECT product_id FROM billing_stripe_products WHERE provider_scope=:scope"), {"scope": scope}).scalar()
        if not product:
            product = self._api("POST", "products", {"name": "Tattica 90 Premium", "metadata[app]": "fantagent"}, "fantagent-product-" + scope)["id"]
            connection.execute(text("INSERT INTO billing_stripe_products(provider_scope,product_id) VALUES(:scope,:product)"), {"scope": scope, "product": product})
        identity = hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:32]
        price = self._api("POST", "prices", {"product": product, "currency": "eur", "unit_amount": str(offer["price_cents"]),
            "recurring[interval]": offer["interval"], "recurring[interval_count]": str(offer["interval_count"]),
            "metadata[app]": "fantagent", "metadata[offer_code]": offer["code"]}, "fantagent-price-" + identity)["id"]
        connection.execute(text("""INSERT INTO billing_stripe_prices(provider_scope,offer_code,price_cents,currency,interval_unit,interval_count,price_id)
            VALUES(:scope,:code,:amount,'eur',:interval,:count,:price)"""), {**params, "price": price})
        return price

    def status(self, user):
        EntitlementService.require_user(user)
        with engine.connect() as connection:
            row = connection.execute(text("""
                SELECT subscription_status, current_period_end, cancel_at_period_end
                FROM billing_customers WHERE user_id = :id AND subscription_id IS NOT NULL
            """), {"id": user["id"]}).mappings().first()
        return {"plans": PlanSettingsService.get(), "configured": self.enabled, "mode": self.mode, "entitlements": EntitlementService.account(user),
                "subscription": {**dict(row), "current_period_end":
                    row["current_period_end"].isoformat() if row["current_period_end"] else None} if row else None}

    def checkout(self, user, offer_code="monthly"):
        EntitlementService.require_user(user)
        if not self.enabled:
            raise HTTPException(503, "Abbonamenti non ancora configurati.")
        from app.services.premium_trial_service import PremiumTrialService
        if EntitlementService.is_premium(user) and not (user.get("role") != "admin"
                and user.get("stored_plan", user["plan"]) not in {"pro", "premium"}
                and PremiumTrialService.active(user["id"])):
            raise HTTPException(409, "Il tuo account dispone gia di Premium.")
        config = PlanSettingsService.get()
        offers = {r["code"]: r for r in PlanSettingsService.offers(config)}
        if offer_code not in offers:
            raise HTTPException(400, "Durata dell’abbonamento non valida.")
        offer = offers[offer_code]
        scope = self._account_scope()
        with engine.begin() as connection:
            # Serialize customer/session creation, including concurrent browser tabs.
            connection.execute(text("SELECT id FROM saas_users WHERE id = :id FOR UPDATE"), {"id": user["id"]})
            row = connection.execute(text("SELECT * FROM billing_customers WHERE user_id = :id"),
                                     {"id": user["id"]}).mappings().first()
            if row:
                if row.get("provider_scope") and row["provider_scope"] != scope:
                    raise HTTPException(409, "Questo profilo di pagamento appartiene a un altro ambiente Stripe.")
                # A delayed webhook must not permit another paid subscription.
                subscriptions = self._api("GET", "subscriptions",
                                          {"customer": row["customer_id"], "status": "all", "limit": "100"})
                if subscriptions.get("has_more") or any(
                    sub.get("status") not in {"canceled", "incomplete_expired"}
                    for sub in subscriptions.get("data", [])
                ):
                    raise HTTPException(409, "Gestisci il tuo abbonamento esistente.")
                if row.get("checkout_session_id"):
                    previous = self._api("GET", "checkout/sessions/" + row["checkout_session_id"])
                    if previous.get("status") == "complete":
                        reference = previous.get("subscription")
                        reference = reference.get("id") if isinstance(reference, dict) else reference
                        inactive = any(sub.get("id") == reference and sub.get("status") in {"canceled", "incomplete_expired"}
                                       for sub in subscriptions.get("data", []))
                        if not reference or not inactive:
                            raise HTTPException(409, "Pagamento in verifica. Aggiorna lo stato del piano prima di riprovare.")
                    if previous.get("status") == "open":
                        if (row.get("checkout_plan_revision") == config["revision"]
                                and (row.get("checkout_offer_code") or "monthly") == offer_code
                                and previous.get("expires_at", 0) > time.time()):
                            return {"url": previous["url"]}
                        # A different duration or price must invalidate the previous payment link.
                        # If a payment races with expiration, fail closed and reconcile on retry.
                        self._api("POST", "checkout/sessions/" + row["checkout_session_id"] + "/expire",
                                  idempotency="fantagent-expire-" + row["checkout_session_id"])
            customer = row["customer_id"] if row else self._api("POST", "customers",
                {"metadata[user_id]": str(user["id"])}, f"fantagent-customer-{user['id']}")["id"]
            if not row:
                connection.execute(text("INSERT INTO billing_customers (user_id, customer_id,provider_scope) VALUES (:id, :customer,:scope)"),
                                   {"id": user["id"], "customer": customer,"scope":scope})
            price_id = self._catalog_price(connection, offer)
            session = self._api("POST", "checkout/sessions", {
                "mode": "subscription", "customer": customer,
                "line_items[0][price]": price_id,
                "line_items[0][quantity]": "1",
                "subscription_data[billing_mode][type]": "flexible",
                "subscription_data[metadata][plan]": "premium",
                "subscription_data[metadata][price_cents]": str(offer["price_cents"]),
                "subscription_data[metadata][offer_code]": offer_code,
                "subscription_data[metadata][billing_interval]": offer["interval"],
                "subscription_data[metadata][billing_interval_count]": str(offer["interval_count"]),
                "client_reference_id": str(user["id"]),
                "subscription_data[metadata][user_id]": str(user["id"]),
                "success_url": self.origin + "/premium?checkout=success",
                "cancel_url": self.origin + "/premium?checkout=cancel",
            }, f"fantagent-checkout-{user['id']}-{config['revision']}-{offer_code}-{row['checkout_session_id'] if row and row['checkout_session_id'] else 'initial'}")
            connection.execute(text("""
                UPDATE billing_customers SET checkout_session_id = :session,
                    checkout_session_url = :url, checkout_expires_at = :expires, checkout_plan_revision = :revision, checkout_offer_code=:offer,provider_scope=:scope
                WHERE user_id = :id
            """), {"id": user["id"], "session": session["id"],
                   "url": session["url"], "expires": session["expires_at"], "revision":config["revision"],"offer":offer_code,"scope":scope})
        return {"url": session["url"]}

    def portal(self, user):
        EntitlementService.require_user(user)
        with engine.connect() as connection:
            row = connection.execute(text("SELECT customer_id, provider_scope FROM billing_customers WHERE user_id = :id"),
                                     {"id": user["id"]}).mappings().first()
        if not row:
            raise HTTPException(409, "Nessun abbonamento da gestire.")
        if row.get("provider_scope") and row["provider_scope"] != self._account_scope():
            raise HTTPException(409, "Questo profilo di pagamento appartiene a un altro ambiente Stripe.")
        return {"url": self._api("POST", "billing_portal/sessions",
                                {"customer": row["customer_id"], "return_url": self.origin + "/premium"})["url"]}

    def _eligible_item(self, subscription, item, connection=None, scope=None):
        price = item.get("price") or {}
        if self.price and price.get("id") == self.price:
            return True
        metadata = subscription.get("metadata") or {}
        code = metadata.get("offer_code", "monthly")
        durations = {"monthly": ("month", 1), "semiannual": ("month", 6), "annual": ("year", 1)}
        recurring = price.get("recurring") or {}
        expected = durations.get(code)
        valid = bool(expected and metadata.get("plan") == "premium"
                    and type(price.get("unit_amount")) is int and price["unit_amount"] > 0
                    and str(price["unit_amount"]) == metadata.get("price_cents")
                    and price.get("currency") == "eur"
                    and (recurring.get("interval"), recurring.get("interval_count", 1)) == expected)
        if not valid or connection is None:
            return False
        return bool(connection.execute(text("""SELECT 1 FROM billing_stripe_prices
            WHERE provider_scope=:scope AND price_id=:price AND offer_code=:code
              AND price_cents=:amount AND currency='eur'
              AND interval_unit=:interval AND interval_count=:count"""),
            {"scope": scope, "price": price.get("id"), "code": code,
             "amount": price["unit_amount"], "interval": expected[0], "count": expected[1]}).first())

    def webhook(self, raw, signature):
        secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
        if not self.enabled or not secret:
            raise HTTPException(503, "Webhook non configurato.")
        try:
            stripe.Webhook.construct_event(raw, signature, secret, tolerance=300)
            event = json.loads(raw)
            event_id, kind, obj = event["id"], event["type"], event["data"]["object"]
            if not isinstance(event_id, str) or not isinstance(kind, str) or not isinstance(obj, dict):
                raise ValueError()
            if type(event.get("livemode")) is not bool or event["livemode"] != (self.mode == "live"):
                raise ValueError()
        except (ValueError, TypeError, KeyError, stripe.SignatureVerificationError):
            raise HTTPException(400, "Firma, ambiente o evento non valido.") from None
        if kind not in {"customer.subscription.created", "customer.subscription.updated",
                        "customer.subscription.deleted", "invoice.paid", "invoice.payment_failed",
                        "checkout.session.completed"}:
            return {"received": True}
        customer = obj.get("customer")
        if not isinstance(customer, str):
            raise HTTPException(400, "Cliente evento non valido.")
        with engine.begin() as connection:
            row = connection.execute(text("SELECT * FROM billing_customers WHERE customer_id = :customer FOR UPDATE"),
                                     {"customer": customer}).mappings().first()
            if not row:
                return {"received": True}
            if connection.execute(text("SELECT 1 FROM billing_webhook_events WHERE event_id = :id"),
                                  {"id": event_id}).first():
                return {"received": True}
            scope = self._account_scope()
            if row.get("provider_scope") and row["provider_scope"] != scope:
                raise HTTPException(400, "Evento per un altro ambiente Stripe.")
            # Retrieve authoritative state under lock: delayed/reordered events cannot restore stale grants.
            subscriptions = self._api("GET", "subscriptions", {"customer": customer, "status": "all", "limit": "100", "expand[0]": "data.latest_invoice"})
            if subscriptions.get("has_more"):
                raise HTTPException(502, "Verifica abbonamento temporaneamente non disponibile.")
            candidates = []
            for sub in subscriptions.get("data", []):
                if sub.get("metadata", {}).get("user_id") != str(row["user_id"]):
                    continue
                items = sub.get("items", {}).get("data", [])
                eligible = [item for item in items if self._eligible_item(sub, item, connection, scope)]
                if eligible:
                    end = max(int(item.get("current_period_end", 0)) for item in eligible)
                    invoice = sub.get("latest_invoice")
                    paid = isinstance(invoice, dict) and (invoice.get("status") == "paid" or invoice.get("paid") is True)
                    active = sub.get("status") == "active" and paid and end > time.time()
                    candidates.append((active, int(sub.get("created", 0)), end, sub))
            chosen = max(candidates, key=lambda item: (item[0], item[1])) if candidates else None
            sub = chosen[3] if chosen else {}
            effective_status = sub.get("status", "inactive")
            if effective_status in {"active", "trialing"} and chosen and not chosen[0]:
                effective_status = "payment_pending"
            connection.execute(text("""
                UPDATE billing_customers SET subscription_id = :subscription,
                    subscription_status = :status, current_period_end = to_timestamp(:period_end),
                    cancel_at_period_end = :cancel, provider_scope=:scope, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = :id
            """), {"id": row["user_id"], "subscription": sub.get("id"),
                   "status": effective_status, "period_end": chosen[2] if chosen else 0,
                   "cancel": bool(sub.get("cancel_at_period_end")), "scope":scope})
            connection.execute(text("INSERT INTO billing_webhook_events (event_id) VALUES (:id)"),
                               {"id": event_id})
        return {"received": True}

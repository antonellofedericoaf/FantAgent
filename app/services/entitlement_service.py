"""Server-side plan decisions and stable previews. Never cache personalized payloads."""
import os
from copy import deepcopy
from contextlib import contextmanager
from app.services.plan_settings_service import PlanSettingsService
from app.services.premium_trial_service import PremiumTrialService
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import text

from app.database.connection import engine


class EntitlementService:
    LIMITS = {"analysis": 3, "player_form": 7, "deals": 7, "probable_lineups": 1}

    @classmethod
    def limits(cls):
        return PlanSettingsService.get()["limits"]

    @classmethod
    @contextmanager
    def operation(cls, user, feature, *, optional=False):
        cls.require_user(user)
        if cls.is_premium(user):
            yield True
            return
        limit = cls.limits()[feature]
        with engine.begin() as c:
            used = c.execute(text("""INSERT INTO entitlement_lifetime_usage(user_id,feature,used)
                SELECT :id,:feature,1 WHERE :limit>0
                ON CONFLICT(user_id,feature) DO UPDATE SET used=entitlement_lifetime_usage.used+1
                WHERE entitlement_lifetime_usage.used<:limit RETURNING used"""),
                {"id":user["id"],"feature":feature,"limit":limit}).scalar()
        if used is None:
            if optional:
                yield False
                return
            raise HTTPException(403, cls.paywall(feature))
        try:
            yield True
        except Exception:
            with engine.begin() as c:
                c.execute(text("""UPDATE entitlement_lifetime_usage SET used=used-1
                    WHERE user_id=:id AND feature=:feature AND used>0"""), {"id":user["id"],"feature":feature})
            raise

    @staticmethod
    def is_premium(user):
        return bool(user and user.get("status", "active") == "active" and (
            user.get("role") == "admin" or user.get("plan") in {"pro", "premium"}
        ))

    @classmethod
    def premium_source(cls, user):
        if user.get("role") == "admin":
            return "admin"
        # pro/premium are explicit legacy/admin grants; billing never changes these.
        if user.get("stored_plan", user.get("plan")) in {"pro", "premium"}:
            return "grant"
        mode = os.getenv("BILLING_MODE", "test")
        account = os.getenv("STRIPE_ACCOUNT_ID", "")
        scope = mode + ":" + (account or "%")
        with engine.connect() as connection:
            active = connection.execute(text("""
                SELECT 1 FROM billing_customers WHERE user_id = :id
                  AND subscription_status = 'active'
                  AND current_period_end > CURRENT_TIMESTAMP
                  AND (provider_scope = :scope OR
                       (:account = '' AND provider_scope LIKE :scope))
            """), {"id": user["id"], "scope": scope,
                    "account": account}).first()
        return "subscription" if active else "trial" if PremiumTrialService.active(user["id"]) else "basic"

    @classmethod
    def effective_plan(cls, user):
        return "basic" if cls.premium_source(user) == "basic" else "premium"

    @staticmethod
    def require_user(user):
        if not user or user.get("status", "active") != "active":
            raise HTTPException(401, "Autenticazione richiesta.")
        return user

    @classmethod
    def require_premium(cls, user, feature):
        cls.require_user(user)
        if not cls.is_premium(user):
            raise HTTPException(403, cls.paywall(feature))

    @classmethod
    def paywall(cls, feature):
        return {"code": "premium_required", "feature": feature,
                "message": "Hai esaurito la prova Basic per questa funzione. Passa a Premium per continuare senza limiti." if feature.startswith("squad_") else "Passa a Premium per continuare.", "upgrade_url": "/premium",
                "limit": cls.limits().get(feature)}

    @classmethod
    def consume_analysis(cls, user):
        cls.require_user(user)
        if cls.is_premium(user):
            return None
        day = datetime.now(ZoneInfo("Europe/Rome")).date()
        with engine.begin() as connection:
            used = connection.execute(text("""
                INSERT INTO entitlement_daily_usage (user_id, usage_day, feature, used)
                SELECT :id, :day, 'analysis', 1 WHERE :limit > 0
                ON CONFLICT (user_id, usage_day, feature) DO UPDATE
                  SET used = entitlement_daily_usage.used + 1
                  WHERE entitlement_daily_usage.used < :limit
                RETURNING used
            """), {"id": user["id"], "day": day, "limit": cls.limits()["analysis"]}).scalar()
            connection.execute(text("""
                DELETE FROM entitlement_daily_usage
                WHERE user_id = :id AND usage_day < :day - 32
            """), {"id": user["id"], "day": day})
        if used is None:
            raise HTTPException(403, cls.paywall("analysis"))
        return {"user_id": user["id"], "feature": "analysis",
                "used": used, "remaining": cls.limits()["analysis"] - used,
                "limit": cls.limits()["analysis"], "day": day.isoformat(), "timezone": "Europe/Rome"}

    @classmethod
    def refund_analysis(cls, user, usage):
        """Release one failed analysis reservation; call once in the error handler.

        usage is the receipt returned by consume_analysis. Use its original
        Rome day even when execution failed after midnight. This is a bounded
        counter adjustment, not an idempotent reservation ledger.
        """
        if usage is None:
            return False
        cls.require_user(user)
        if not isinstance(usage, dict):
            return False
        if usage.get("user_id", user["id"]) != user["id"]:
            return False
        if usage.get("feature", "analysis") != "analysis":
            return False
        if type(usage.get("used")) is not int or not 1 <= usage["used"] <= cls.limits()["analysis"]:
            return False
        try:
            day = date.fromisoformat(usage["day"])
        except (KeyError, TypeError, ValueError):
            return False
        if day > datetime.now(ZoneInfo("Europe/Rome")).date():
            return False
        # One conditional UPDATE serializes concurrent reservations/refunds.
        # Never compare used with the receipt's ordinal: another reservation
        # may have legitimately incremented the same row since this one.
        with engine.begin() as connection:
            used = connection.execute(text("""
                UPDATE entitlement_daily_usage
                SET used = used - 1
                WHERE user_id = :id AND usage_day = :day
                  AND feature = 'analysis' AND used > 0
                RETURNING used
            """), {"id": user["id"], "day": day}).scalar()
        return used is not None

    @classmethod
    def account(cls, user):
        cls.require_user(user)
        day = datetime.now(ZoneInfo("Europe/Rome")).date()
        with engine.connect() as connection:
            used = connection.execute(text("""
                SELECT used FROM entitlement_daily_usage
                WHERE user_id = :id AND usage_day = :day AND feature = 'analysis'
            """), {"id": user["id"], "day": day}).scalar() or 0
        premium = cls.is_premium(user)
        with engine.connect() as connection:
            trial_used = dict(connection.execute(text("SELECT feature,used FROM entitlement_lifetime_usage WHERE user_id=:id"), {"id":user["id"]}).all())
        with engine.connect() as connection:
            simulation_used = connection.execute(text(
                "SELECT count(*) FROM league_simulation_trial_uses WHERE user_id=:id"),
                {"id":user["id"]}).scalar() or 0
        simulation_limit = cls.limits()["league_simulation"]
        simulation_usage = {"used":simulation_used,"limit":None if premium else simulation_limit,
                            "remaining":None if premium else max(0,simulation_limit-simulation_used),
                            "period":"account"}
        trials = {name:{"used":trial_used.get(name,0),"limit":None if premium else cap,
                       "remaining":None if premium else max(0,cap-trial_used.get(name,0)),"period":"account"}
                  for name,cap in cls.limits().items() if name.startswith("squad_")}
        return {"plan": "premium" if premium else "basic", "premium": premium,
                "limits": cls.limits(),
                "analysis": {"used": used, "limit": None if premium else cls.limits()["analysis"],
                             "remaining": None if premium else max(0, cls.limits()["analysis"] - used),
                             "timezone": "Europe/Rome", "day": day.isoformat()},
                "upgrade_url": "/premium", "squad_trials":trials, "league_simulation":simulation_usage,
                "trial": PremiumTrialService.status(user)}

    @classmethod
    def preview(cls, user, payload, feature, rows_key="rows"):
        """Call on CANONICAL unfiltered full data, before sorting/filtering/pagination.

        Identity/direct-detail guards must use the same canonical selected rows.
        Always deep-copy: the shared service cache must remain complete.
        """
        cls.require_user(user)
        if cls.is_premium(user):
            return deepcopy(payload)
        limit = cls.limits()[feature]
        result = deepcopy(payload)
        rows = result if isinstance(result, list) else result[rows_key]
        visible = rows[:limit]
        if isinstance(result, list):
            return visible
        result[rows_key] = visible
        result["entitlement"] = {**cls.paywall(feature), "locked": len(rows) > limit,
                                 "visible": len(visible), "total": len(rows)}
        return result

    @classmethod
    def require_preview_identity(cls, user, canonical_rows, identity, feature, id_key):
        cls.require_user(user)
        if not cls.is_premium(user) and str(identity) not in {
            str(row[id_key]) for row in canonical_rows[:cls.limits()[feature]]
        }:
            raise HTTPException(403, cls.paywall(feature))

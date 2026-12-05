"""One opt-in Premium trial per account. Expiry is checked at request time."""
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine
from app.services.site_access_service import SiteAccessService


class PremiumTrialService:
    @staticmethod
    def active(user_id):
        with engine.connect() as c:
            return bool(c.execute(text("""SELECT 1 FROM premium_trials
                WHERE user_id=:id AND expires_at>CURRENT_TIMESTAMP AND revoked_at IS NULL"""), {"id": user_id}).scalar())

    @classmethod
    def status(cls, user, config=None):
        config = config or SiteAccessService.get()
        row = None
        if user and user.get("id"):
            with engine.connect() as c:
                row = c.execute(text("""SELECT started_at,expires_at,duration_days,revoked_at,
                    expires_at>CURRENT_TIMESTAMP AND revoked_at IS NULL AS active FROM premium_trials WHERE user_id=:id"""),
                    {"id": user["id"]}).mappings().first()
        return {"enabled": config["trial_enabled"], "days": config["trial_days"],
                "eligible": bool(user and user.get("id") and user.get("status", "active") == "active"
                                 and user.get("role") != "admin"
                                 and user.get("plan") not in {"premium", "pro"}
                                 and not row and config["trial_enabled"]),
                "claimed": bool(row), "active": bool(row and row["active"] and user.get("premium_source", "trial") == "trial"),
                "started_at": row["started_at"].isoformat() if row else None,
                "expires_at": row["expires_at"].isoformat() if row else None,
                "duration_days": row["duration_days"] if row else None,
                "revoked_at": row["revoked_at"].isoformat() if row and row["revoked_at"] else None}

    @classmethod
    def start(cls, user):
        if not user or not user.get("id"):
            raise HTTPException(401, "Accedi per attivare la prova.")
        with engine.begin() as c:
            row = c.execute(text("SELECT role,plan,status FROM saas_users WHERE id=:id FOR UPDATE"),
                            {"id": user["id"]}).mappings().first()
            settings = c.execute(text("SELECT trial_enabled,trial_days FROM site_access_settings WHERE id=1 FOR SHARE")).mappings().one()
            if not row or row["status"] != "active":
                raise HTTPException(403, "Account non attivo.")
            if not settings["trial_enabled"]:
                raise HTTPException(403, "La prova Premium non è attualmente disponibile.")
            from app.services.entitlement_service import EntitlementService
            if row["role"] == "admin" or EntitlementService.effective_plan({**dict(row), "id": user["id"]}) == "premium":
                raise HTTPException(409, "Premium è già attivo sul tuo account.")
            created = c.execute(text("""INSERT INTO premium_trials(user_id,expires_at,duration_days)
                VALUES (:id,CURRENT_TIMESTAMP+(:days * INTERVAL '1 day'),:days)
                ON CONFLICT(user_id) DO NOTHING RETURNING user_id"""),
                {"id": user["id"], "days": settings["trial_days"]}).scalar()
            if created is None:
                raise HTTPException(409, "Hai già utilizzato la prova Premium con questo account.")
            from app.services.admin_user_service import audit,trial_snapshot
            saved=c.execute(text("SELECT * FROM premium_trials WHERE user_id=:id"),{"id":user["id"]}).mappings().one()
            audit(c,user["id"],user["id"],"TRIAL_STARTED",{"trial":None},{"trial":trial_snapshot(saved)})
            c.execute(text("UPDATE saas_users SET admin_revision=admin_revision+1 WHERE id=:id"),{"id":user["id"]})
        return cls.status({**user, "plan": "premium", "premium_source": "trial"})

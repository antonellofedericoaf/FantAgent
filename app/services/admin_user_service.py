
"""Administrative account and trial controls, with minimal change history."""
import json
import os
from datetime import datetime,timezone
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine

def iso(value):
    return value.isoformat() if value else None

def trial_snapshot(row):
    if not row:
        return None
    return {k:iso(row[k]) if k in {"started_at","expires_at","revoked_at"} else row.get(k)
            for k in ("started_at","expires_at","duration_days","revoked_at","revoked_by")}

def audit(c,target,actor,action,before,after):
    c.execute(text("""INSERT INTO admin_user_audit(target_user_id,actor_user_id,action,before_data,after_data)
        VALUES(:target,:actor,:action,CAST(:before AS jsonb),CAST(:after AS jsonb))"""),
        {"target":target,"actor":actor,"action":action,"before":json.dumps(before),"after":json.dumps(after)})

def require_admin(c,user):
    actor=c.execute(text("SELECT role,status FROM saas_users WHERE id=:u FOR UPDATE"),{"u":user["id"]}).mappings().first()
    if not actor or actor["role"]!="admin" or actor["status"]!="active":
        raise HTTPException(403,"Operazione riservata a un amministratore attivo.")

class AdminUserService:
    @staticmethod
    def list():
        mode=os.getenv("BILLING_MODE","test")
        account=os.getenv("STRIPE_ACCOUNT_ID","")
        scope=mode+":"+(account or "%")
        with engine.connect() as c:
            settings=c.execute(text("SELECT trial_enabled,trial_days FROM site_access_settings WHERE id=1")).mappings().one()
            data=c.execute(text("""SELECT u.id,u.email,u.display_name,u.role,u.is_superuser,u.plan,u.status,u.workspace_name,
                u.favorite_team,u.created_at,u.last_login_at,u.email_verified_at,u.admin_revision,
                t.started_at,t.expires_at,t.duration_days,t.revoked_at,t.revoked_by,
                EXISTS(SELECT 1 FROM billing_customers b WHERE b.user_id=u.id AND b.subscription_status='active'
                    AND b.current_period_end>now() AND (b.provider_scope=:scope OR (:account='' AND b.provider_scope LIKE :scope))) AS subscription_active,
                EXISTS(SELECT 1 FROM admin_user_audit a WHERE a.target_user_id=u.id AND
                    (a.action IN('TRIAL_STARTED','TRIAL_GRANTED') OR a.before_data->'trial' IS NOT NULL)) AS trial_history
                FROM saas_users u LEFT JOIN premium_trials t ON t.user_id=u.id ORDER BY u.created_at DESC,u.id DESC"""),
                {"scope":scope,"account":account}).mappings().all()
        now=datetime.now(timezone.utc);result=[]
        for raw in data:
            row=dict(raw);has_trial=row["started_at"] is not None
            active=has_trial and row["revoked_at"] is None and row["expires_at"]>now
            source="admin" if row["role"]=="admin" else "grant" if row["plan"] in {"premium","pro"} else "subscription" if row["subscription_active"] else "trial" if active else "basic"
            trial_state="revoked" if row["revoked_at"] else "active" if active else "expired" if has_trial else "never"
            result.append({k:iso(v) if isinstance(v,datetime) else v for k,v in row.items()
                if k not in {"started_at","expires_at","duration_days","revoked_at","revoked_by","trial_history"}}|{
                "effective_plan":"basic" if source=="basic" else "premium","premium_source":source,
                "effective_access":"suspended" if row["status"]!="active" else "admin" if source=="admin" else "basic" if source=="basic" else "premium",
                "trial":{"state":trial_state,"claimed":has_trial,"ever_claimed":has_trial or row["trial_history"],
                    "active":bool(active),"started_at":iso(row["started_at"]),"expires_at":iso(row["expires_at"]),
                    "duration_days":row["duration_days"],"revoked_at":iso(row["revoked_at"]),
                    "eligible":bool(not has_trial and settings["trial_enabled"] and row["status"]=="active" and source=="basic")},
                "default_trial_days":settings["trial_days"]})
        return result

    @staticmethod
    def update(user_id,actor,changes,revision=None):
        with engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('admin-users',0))"))
            require_admin(c,actor)
            row=c.execute(text("SELECT id,plan,role,is_superuser,status,admin_revision FROM saas_users WHERE id=:u FOR UPDATE"),{"u":user_id}).mappings().first()
            if not row:
                raise HTTPException(404,"Utente non trovato.")
            if row["is_superuser"] and not c.execute(text("SELECT is_superuser FROM saas_users WHERE id=:u"),{"u":actor["id"]}).scalar():
                raise HTTPException(403,"Solo il SuperUser può modificare questa utenza.")
            if revision is not None and revision!=row["admin_revision"]:
                raise HTTPException(409,"Questo utente è cambiato. Aggiorna la tabella prima di salvare.")
            if not changes:
                raise HTTPException(422,"Indica almeno un campo da aggiornare.")
            if changes.get("plan") not in {None,"basic","scout","pro","premium","admin"} or changes.get("role") not in {None,"user","admin"} or changes.get("status") not in {None,"active","suspended"}:
                raise HTTPException(422,"Piano, ruolo o stato non valido.")
            if user_id==actor["id"] and (changes.get("role")=="user" or changes.get("status")=="suspended"):
                raise HTTPException(400,"Non puoi sospendere o declassare il tuo account admin.")
            new={**dict(row),**changes}
            if row["role"]=="admin" and row["status"]=="active" and (new["role"]!="admin" or new["status"]!="active"):
                remaining=c.execute(text("SELECT count(*) FROM saas_users WHERE role='admin' AND status='active' AND id<>:u"),{"u":user_id}).scalar()
                if not remaining:
                    raise HTTPException(409,"Deve rimanere almeno un amministratore attivo.")
            modified={k:v for k,v in changes.items() if v!=row[k]}
            if not modified:
                return {"ok":True,"unchanged":True}
            c.execute(text("""UPDATE saas_users SET plan=:p,role=:r,status=:s,admin_revision=admin_revision+1,
                suspended_at=CASE WHEN :s='suspended' THEN COALESCE(suspended_at,now()) ELSE NULL END WHERE id=:u"""),
                {"p":new["plan"],"r":new["role"],"s":new["status"],"u":user_id})
            fields=set(modified)
            audit(c,user_id,actor["id"],"ACCOUNT_UPDATED",{k:row[k] for k in fields},{k:new[k] for k in fields})
        return {"ok":True}

    @staticmethod
    def trial(user_id,actor,action,days,revision):
        if action not in {"grant","revoke","reset"} or not 1<=days<=90:
            raise HTTPException(422,"Azione o durata della prova non valida.")
        with engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('admin-users',0))"))
            require_admin(c,actor)
            user=c.execute(text("SELECT id,role,plan,status,admin_revision FROM saas_users WHERE id=:u FOR UPDATE"),{"u":user_id}).mappings().first()
            if not user:
                raise HTTPException(404,"Utente non trovato.")
            if revision!=user["admin_revision"]:
                raise HTTPException(409,"Questo utente è cambiato. Ricarica prima di modificare la prova.")
            previous=c.execute(text("SELECT * FROM premium_trials WHERE user_id=:u FOR UPDATE"),{"u":user_id}).mappings().first()
            before=trial_snapshot(previous)
            if action=="grant":
                if user["role"]=="admin" or user["status"]!="active":
                    raise HTTPException(409,"Attiva la prova su un partecipante con account attivo.")
                c.execute(text("""INSERT INTO premium_trials(user_id,started_at,expires_at,duration_days)
                    VALUES(:u,now(),now()+:d*interval '1 day',:d) ON CONFLICT(user_id) DO UPDATE SET
                    started_at=EXCLUDED.started_at,expires_at=EXCLUDED.expires_at,duration_days=EXCLUDED.duration_days,
                    revoked_at=NULL,revoked_by=NULL"""),{"u":user_id,"d":days})
            elif action=="revoke":
                if not previous or previous["revoked_at"] is not None:
                    raise HTTPException(409,"Non c'è una prova da terminare.")
                c.execute(text("UPDATE premium_trials SET revoked_at=now(),revoked_by=:a WHERE user_id=:u"),{"u":user_id,"a":actor["id"]})
            else:
                c.execute(text("DELETE FROM premium_trials WHERE user_id=:u"),{"u":user_id})
            after=c.execute(text("SELECT * FROM premium_trials WHERE user_id=:u"),{"u":user_id}).mappings().first()
            audit(c,user_id,actor["id"],{"grant":"TRIAL_GRANTED","revoke":"TRIAL_REVOKED","reset":"TRIAL_RESET"}[action],
                {"trial":before},{"trial":trial_snapshot(after)})
            c.execute(text("UPDATE saas_users SET admin_revision=admin_revision+1 WHERE id=:u"),{"u":user_id})
        return {"ok":True,"action":action}

    @staticmethod
    def history(user_id):
        with engine.connect() as c:
            exists=c.execute(text("SELECT id FROM saas_users WHERE id=:u"),{"u":user_id}).scalar()
            if not exists:
                raise HTTPException(404,"Utente non trovato.")
            return [dict(r) for r in c.execute(text("""SELECT a.id,a.action,a.before_data,a.after_data,a.created_at,
                a.actor_user_id,u.display_name AS actor_name FROM admin_user_audit a
                LEFT JOIN saas_users u ON u.id=a.actor_user_id WHERE a.target_user_id=:u ORDER BY a.id DESC LIMIT 50"""),{"u":user_id}).mappings()]

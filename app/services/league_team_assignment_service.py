
"""Commissioner invitations and reversible team ownership, independent from roster data."""
import hashlib
import hmac
import os
import re
import smtplib
from email.utils import parseaddr
from app.services.managed_league_common import *

def email_key(value):
    email=str(value or "").strip().lower()
    if len(email)>320 or any(c in email for c in ",;") or parseaddr(email)[1]!=email or not re.fullmatch(r"[^@\s\x00-\x1f<>]+@[^@\s\x00-\x1f<>]+\.[^@\s\x00-\x1f<>]+",email):
        fail("Inserisci un indirizzo email valido.")
    return email

def recipient(c,user):
    if not user or not user.get("id"):
        fail("Accedi per leggere gli inviti.",401)
    row=one(c,"SELECT id,email,email_verified_at,status FROM saas_users WHERE id=:u",u=user["id"])
    if not row or row["status"]!="active":
        fail("Account non attivo.",403)
    return row

def token_for(invite):
    secret=os.getenv("AUTH_SECRET")
    if not secret:
        fail("Servizio inviti non configurato.",503)
    payload=dump([invite["id"],invite["team_id"],invite["email_key"],int(invite["expires_at"].timestamp())])
    signature=hmac.new(secret.encode(),("team-invite:"+payload).encode(),hashlib.sha256).hexdigest()
    return invite["id"]+"."+signature

def current_team(c,sid,tid,revision):
    team=one(c,"SELECT * FROM league_teams WHERE id=:t AND season_id=:s FOR UPDATE",t=tid,s=sid)
    if not team:
        fail("Squadra non trovata.",404)
    if team["assignment_revision"]!=revision:
        fail("L'assegnazione è cambiata. Aggiorna la lega prima di continuare.",409)
    return team

def apply_assignment(c,sid,team,new_user_id,actor,reason):
    """Call only after a commissioner decision or acceptance by the verified invitee."""
    old=team["user_id"]
    if old==new_user_id:
        return
    if new_user_id and one(c,"SELECT id FROM league_teams WHERE season_id=:s AND user_id=:u AND id<>:t",
        s=sid,u=new_user_id,t=team["id"]):
        fail("Il partecipante ha già una squadra in questa stagione.",409)
    from app.services.managed_league_lineups import freeze_due
    freeze_due(c,sid)
    changed=run(c,"""UPDATE league_teams SET user_id=:u,assignment_revision=assignment_revision+1
        WHERE id=:t AND assignment_revision=:v AND user_id IS NOT DISTINCT FROM :old RETURNING id""",
        u=new_user_id,t=team["id"],v=team["assignment_revision"],old=old).scalar()
    if not changed:
        fail("L'assegnazione è stata modificata. Ricarica la lega.",409)
    # Team lineups, results, credits and roster remain attached to the same team.
    cancelled=run(c,"""UPDATE league_trades SET status='CANCELLED',resolved_at=now()
        WHERE season_id=:s AND status IN('PENDING','PENDING_ADMIN')
        AND (proposer_team_id=:t OR receiver_team_id=:t)""",s=sid,t=team["id"]).rowcount
    run(c,"""UPDATE league_team_claims cl SET status='REJECTED',resolved_at=now()
        FROM league_teams t WHERE t.id=cl.team_id AND t.season_id=:s AND cl.status='PENDING'
        AND (cl.team_id=:t OR (:u IS NOT NULL AND cl.user_id=:u))""",s=sid,t=team["id"],u=new_user_id)
    run(c,"UPDATE league_team_invitations SET status='REVOKED',resolved_at=now(),resolved_by=:a WHERE team_id=:t AND status='PENDING'",
        t=team["id"],a=actor["id"])
    log(c,sid,actor,"ASSEGNAZIONE_RIMOSSA" if new_user_id is None else "ASSEGNAZIONE",
        ("Rimossa associazione di " if new_user_id is None else "Aggiornata associazione di ")+team["team_name"],
        {"team_id":team["id"],"previous_user_id":old,"user_id":new_user_id,"reason":reason,"cancelled_pending_trades":cancelled})

class LeagueTeamAssignmentService:
    @staticmethod
    def remove(lid,sid,tid,user,revision,expected_user_id,reason):
        with engine.begin() as c:
            season(c,lid,sid,user,admin=True,lock=True)
            team=current_team(c,sid,tid,revision)
            if team["user_id"]!=expected_user_id or expected_user_id is None:
                fail("L'associazione da rimuovere non è più quella visualizzata.",409)
            apply_assignment(c,sid,team,None,user,reason)
        return {"removed":True}

    @staticmethod
    def invite(lid,sid,tid,user,email,revision,public_base):
        email=email_key(email)
        with engine.begin() as c:
            league,s=season(c,lid,sid,user,admin=True,lock=True)
            if s["status"]=="ARCHIVED":
                fail("La stagione è archiviata.",409)
            team=current_team(c,sid,tid,revision)
            target=one(c,"SELECT id,status FROM saas_users WHERE lower(email)=:e",e=email)
            if target:
                if target["status"]!="active":
                    fail("Questo account non è attivo.",409)
                if target["id"]==team["user_id"]:
                    fail("La squadra è già associata a questo account.",409)
                if one(c,"SELECT id FROM league_teams WHERE season_id=:s AND user_id=:u",s=sid,u=target["id"]):
                    fail("Questo partecipante ha già una squadra nella stagione.",409)
            count=run(c,"SELECT count(*) FROM league_team_invitations WHERE season_id=:s AND created_at>now()-interval '1 day'",s=sid).scalar_one()
            if count>=100:
                fail("Limite di 100 inviti per stagione in 24 ore raggiunto.",429)
            run(c,"UPDATE league_team_invitations SET status='REVOKED',resolved_at=now(),resolved_by=:a WHERE team_id=:t AND status='PENDING'",t=tid,a=user["id"])
            key=uid()
            invite=one(c,"""INSERT INTO league_team_invitations(id,season_id,team_id,recipient_email,email_key,
                expected_user_id,assignment_revision,created_by) VALUES(:i,:s,:t,:e,:e,:old,:v,:a) RETURNING *""",
                i=key,s=sid,t=tid,e=email,old=team["user_id"],v=revision,a=user["id"])
            log(c,sid,user,"INVITO_SQUADRA","Creato invito per "+team["team_name"],{"invitation_id":key,"team_id":tid})
        token=token_for(invite)
        base=(os.getenv("APP_BASE_URL") or public_base).rstrip("/")
        link=base+("/T90Leagues?competition=premier-league&view=leagues" if current_scope.get() else "/app?view=managed-leagues")+"#team-invite="+token
        delivery="not_configured"
        if os.getenv("SMTP_HOST"):
            from app.services.email_service import EmailService
            try:
                result=EmailService().send(email,"Tattica90: invito a gestire "+team["team_name"],
                    "Sei stato invitato a gestire "+team["team_name"]+" nella lega "+league["name"]+
                    " ("+s["season"]+").\n\nAccedi o registrati con questa email e accetta l'invito:\n"+link+
                    "\n\nL'invito scade tra 7 giorni. La squadra verrà associata solo dopo la tua accettazione.")
                delivery="smtp" if result.get("sent") else "not_configured"
            except (OSError,ValueError,smtplib.SMTPException):
                delivery="failed"
        with engine.begin() as c:
            run(c,"UPDATE league_team_invitations SET delivery_status=:d WHERE id=:i",d=delivery,i=key)
        return {"id":key,"token":token,"link":link,"delivery_status":delivery,"expires_at":invite["expires_at"],
            "message":"Email inviata." if delivery=="smtp" else
            "Invito creato. Configura l'invio email oppure condividi il link; il destinatario registrato lo vede anche in Le mie leghe."
            if delivery=="not_configured" else "Invito creato, ma l'email non è stata inviata. Puoi condividere il link o riprovare."}

    @staticmethod
    def inbox(user):
        with engine.connect() as c:
            person=recipient(c,user)
            return rows(c,"""SELECT i.id,i.expires_at,t.team_name,l.name AS league_name,s.season,
                i.expected_user_id IS NOT NULL AS reassignment FROM league_team_invitations i
                JOIN league_teams t ON t.id=i.team_id JOIN league_seasons s ON s.id=i.season_id
                JOIN leagues l ON l.id=s.league_id WHERE i.email_key=:e AND i.status='PENDING'
                AND i.expires_at>now() ORDER BY i.created_at DESC""",e=person["email"].lower())

    @staticmethod
    def preview(user,token):
        key=token.split(".",1)[0]
        with engine.connect() as c:
            person=recipient(c,user)
            invite=one(c,"""SELECT i.*,t.team_name,l.name AS league_name,s.season
                FROM league_team_invitations i JOIN league_teams t ON t.id=i.team_id
                JOIN league_seasons s ON s.id=i.season_id JOIN leagues l ON l.id=s.league_id WHERE i.id=:i""",i=key)
        if not invite or not hmac.compare_digest(token_for(invite),token):
            fail("Invito non valido.",404)
        if invite["email_key"]!=person["email"].lower():
            fail("Accedi con l'email destinataria di questo invito.",403)
        if invite["status"]!="PENDING" or invite["expires_at"]<=datetime.now(timezone.utc):
            fail("Invito scaduto o già gestito.",409)
        return {k:invite[k] for k in ("id","team_name","league_name","season","expires_at")}

    @staticmethod
    def respond(user,key,accept):
        with engine.begin() as c:
            person=recipient(c,user)
            located=one(c,"SELECT season_id FROM league_team_invitations WHERE id=:i",i=key)
            if not located:
                fail("Invito non trovato.",404)
            sid=located["season_id"]
            run(c,"SELECT pg_advisory_xact_lock(hashtextextended(:k,0))",k="managed-league:"+sid)
            invite=one(c,"SELECT * FROM league_team_invitations WHERE id=:i FOR UPDATE",i=key)
            if invite["email_key"]!=person["email"].lower():
                fail("Invito non trovato per il tuo account.",404)
            if accept and invite["status"]=="ACCEPTED" and invite["resolved_by"]==user["id"]:
                team=one(c,"SELECT league_id,season_id,user_id FROM league_teams WHERE id=:i",i=invite["team_id"])
                if team and team["user_id"]==user["id"]:
                    return {"accepted":True,"league_id":team["league_id"],"season_id":sid,"unchanged":True}
            if invite["status"]!="PENDING" or invite["expires_at"]<=datetime.now(timezone.utc):
                fail("Invito scaduto o già gestito.",409)
            if accept:
                if not person["email_verified_at"]:
                    fail("Verifica l'indirizzo email del tuo account prima di accettare.",403)
                s=one(c,"SELECT * FROM league_seasons WHERE id=:s FOR UPDATE",s=sid)
                if s["status"]=="ARCHIVED":
                    fail("La stagione è archiviata.",409)
                team=current_team(c,sid,invite["team_id"],invite["assignment_revision"])
                if team["user_id"]!=invite["expected_user_id"]:
                    fail("L'assegnazione è cambiata dopo l'invito. Chiedi un nuovo invito.",409)
                run(c,"INSERT INTO league_members(league_id,user_id) VALUES(:l,:u) ON CONFLICT DO NOTHING",l=s["league_id"],u=user["id"])
                apply_assignment(c,sid,team,user["id"],user,"Invito dell'amministratore accettato")
                run(c,"""UPDATE league_team_invitations SET status='REVOKED',resolved_at=now(),resolved_by=:u
                    WHERE season_id=:s AND email_key=:e AND status='PENDING'""",s=sid,e=invite["email_key"],u=user["id"])
            run(c,"UPDATE league_team_invitations SET status=:a,resolved_at=now(),resolved_by=:u WHERE id=:i",
                a="ACCEPTED" if accept else "DECLINED",u=user["id"],i=key)
            league_id=one(c,"SELECT league_id FROM league_seasons WHERE id=:s",s=sid)["league_id"]
        return {"accepted":accept,"league_id":league_id,"season_id":sid}

    @staticmethod
    def revoke(lid,sid,key,user):
        with engine.begin() as c:
            season(c,lid,sid,user,admin=True,lock=True)
            changed=run(c,"""UPDATE league_team_invitations SET status='REVOKED',resolved_at=now(),resolved_by=:u
                WHERE id=:i AND season_id=:s AND status='PENDING' RETURNING id""",i=key,s=sid,u=user["id"]).scalar()
            if not changed:
                fail("Invito non disponibile.",409)
        return {"revoked":True}

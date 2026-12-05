"""Private, expiring imports and explicit public snapshots; uploaded files are never stored."""
import hashlib
import json
import secrets
import time
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine
from app.services.guest_profile_service import GuestProfileService


class LeagueSimulationStore:
    @staticmethod
    def owner(request):
        user = getattr(request.state, "user", None)
        return (user or {}).get("id"), GuestProfileService.visitor(request)[0]

    @classmethod
    def create(cls, request, document):
        user_id, visitor = cls.owner(request)
        user = getattr(request.state, "user", None) or {}
        cap = 100 if user.get("plan") in {"premium","pro"} else 20 if user_id else 5
        if user.get("role") == "admin":
            cap = 1000
        identity = "u:"+str(user_id) if user_id else "v:"+visitor
        key = secrets.token_urlsafe(24)
        with engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:identity,0))"), {"identity":"simulator:"+identity})
            used = c.execute(text("""SELECT count(*) FROM league_simulations
                WHERE created_at>CURRENT_TIMESTAMP-INTERVAL '1 day'
                AND ((:uid IS NOT NULL AND user_id=:uid) OR (:uid IS NULL AND visitor_hash=:visitor))"""),
                {"uid":user_id,"visitor":visitor}).scalar()
            if used >= cap:
                raise HTTPException(429, "Hai raggiunto il limite giornaliero di caricamenti ("+str(cap)+").")
            c.execute(text("""INSERT INTO league_simulations(id,user_id,visitor_hash,document)
                VALUES (:id,:uid,:visitor,CAST(:document AS jsonb))"""),
                {"id":key,"uid":user_id,"visitor":visitor,"document":json.dumps(document)})
            c.execute(text("""DELETE FROM league_simulations WHERE id IN
                (SELECT id FROM league_simulations WHERE expires_at<CURRENT_TIMESTAMP LIMIT 25 FOR UPDATE SKIP LOCKED)"""))
        return key

    @classmethod
    def load(cls, request, key, match_index=None):
        user_id, visitor = cls.owner(request)
        with engine.begin() as c:
            row = c.execute(text("""SELECT * FROM league_simulations
                WHERE id=:id AND expires_at>CURRENT_TIMESTAMP FOR UPDATE"""), {"id":key}).mappings().first()
            if not row or not ((user_id is not None and row["user_id"] == user_id) or (row["user_id"] is None and row["visitor_hash"] == visitor)):
                raise HTTPException(404, "Caricamento non trovato o scaduto. Ricarica il file.")
            document = row["document"]
            if match_index is not None and not 0 <= match_index < len(document["fixtures"]):
                raise HTTPException(422, "Partita non valida.")
            if not user_id and match_index is not None:
                if row["guest_match_index"] is not None and row["guest_match_index"] != match_index:
                    raise HTTPException(401, {"code":"registration_required","page":"league-simulator",
                        "message":"La prova pubblica include una partita per caricamento. Registrati per analizzare tutta la lega.",
                        "signup_url":"/?signup=1","login_url":"/?login=1"})
                c.execute(text("UPDATE league_simulations SET guest_match_index=:idx WHERE id=:id"),
                          {"id":key,"idx":match_index})
        return document

    @classmethod
    def replace_image(cls, request, key, document, expected_revision):
        user_id, visitor = cls.owner(request)
        with engine.begin() as c:
            changed = c.execute(text("""UPDATE league_simulations SET document=CAST(:document AS jsonb)
                WHERE id=:id AND expires_at>CURRENT_TIMESTAMP AND document->>'format'='image_ocr'
                AND (document->'ocr'->>'revision')::integer=:revision
                AND ((:uid IS NOT NULL AND user_id=:uid) OR (user_id IS NULL AND visitor_hash=:visitor))
                RETURNING id"""), {"id":key,"uid":user_id,"visitor":visitor,
                                  "revision":expected_revision,"document":json.dumps(document)}).scalar()
        if changed is None:
            raise HTTPException(409,"Caricamento scaduto o revisione modificata. Ricarica lo screenshot.")

    @staticmethod
    def remember(key, reports, fingerprints, *, user=None, trial_keys=None):
        snapshots = {}
        for report, fingerprint in zip(reports, fingerprints):
            token = secrets.token_urlsafe(24)
            snapshots[token] = {"fingerprint":fingerprint,"result":report.copy(),"created":time.time()}
            report["snapshot_token"] = token
        with engine.begin() as c:
            from app.services.entitlement_service import EntitlementService
            usage = None
            if user and not EntitlementService.is_premium(user):
                uid = user["id"]
                cap = EntitlementService.limits()["league_simulation"]
                c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id,0))"),
                          {"id":"simulation-trial:"+str(uid)})
                used_keys = set(c.execute(text(
                    "SELECT simulation_key FROM league_simulation_trial_uses WHERE user_id=:uid"),
                    {"uid":uid}).scalars())
                new_keys = set(trial_keys or []) - used_keys
                if len(used_keys) + len(new_keys) > cap:
                    detail = EntitlementService.paywall("league_simulation")
                    detail["message"] = "Hai usato le simulazioni VT90 incluse in Basic. Riaprire e correggere una partita già simulata non consuma altre prove."
                    raise HTTPException(403, detail)
                for trial_key in sorted(new_keys):
                    c.execute(text("""INSERT INTO league_simulation_trial_uses(user_id,simulation_key)
                        VALUES (:uid,:key) ON CONFLICT DO NOTHING"""), {"uid":uid,"key":trial_key})
                count = len(used_keys) + len(new_keys)
                usage = {"feature":"league_simulation","used":count,"limit":cap,
                         "remaining":max(0,cap-count),"period":"account"}
            document = c.execute(text("SELECT document FROM league_simulations WHERE id=:id FOR UPDATE"),
                                 {"id":key}).scalar_one()
            saved = document.get("snapshots",{})
            saved.update(snapshots)
            saved = dict(sorted(saved.items(),key=lambda item:item[1]["created"],reverse=True)[:40])
            c.execute(text("""UPDATE league_simulations SET document=jsonb_set(document,'{snapshots}',CAST(:data AS jsonb))
                WHERE id=:id"""), {"id":key,"data":json.dumps(saved)})
        return usage

    @classmethod
    def share(cls, request, key, result):
        user_id, visitor = cls.owner(request)
        fingerprint = hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=True).encode()).hexdigest()
        with engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:id,0))"), {"id":"sim-share:"+key})
            existing = c.execute(text("""SELECT token FROM league_simulation_shares
                WHERE simulation_id=:id AND fingerprint=:fp AND expires_at>CURRENT_TIMESTAMP"""),
                {"id":key,"fp":fingerprint}).scalar()
            if existing:
                return existing
            count = c.execute(text("SELECT count(*) FROM league_simulation_shares WHERE simulation_id=:id"),
                              {"id":key}).scalar()
            if count >= 20:
                raise HTTPException(429,"Puoi pubblicare fino a 20 versioni per caricamento.")
            token = secrets.token_urlsafe(24)
            c.execute(text("""INSERT INTO league_simulation_shares(token,simulation_id,user_id,visitor_hash,result,fingerprint)
                VALUES (:token,:id,:uid,:visitor,CAST(:result AS jsonb),:fp)"""),
                {"token":token,"id":key,"uid":user_id,"visitor":visitor,"result":json.dumps(result),"fp":fingerprint})
            c.execute(text("""DELETE FROM league_simulation_shares WHERE token IN
                (SELECT token FROM league_simulation_shares WHERE expires_at<CURRENT_TIMESTAMP LIMIT 25 FOR UPDATE SKIP LOCKED)"""))
        return token

    @staticmethod
    def public(token):
        with engine.connect() as c:
            row = c.execute(text("""SELECT result FROM league_simulation_shares
                WHERE token=:token AND expires_at>CURRENT_TIMESTAMP"""), {"token":token}).scalar()
        if row is None:
            raise HTTPException(404,"Condivisione non trovata o scaduta.")
        return row


    @classmethod
    def association_owner(cls, request):
        uid, visitor = cls.owner(request)
        return "u:"+str(uid) if uid else "v:"+visitor

    @classmethod
    def associations(cls, request):
        with engine.connect() as c:
            rows = c.execute(text("""SELECT source_name,source_role,club_code,player_id
                FROM league_simulator_player_associations WHERE owner_key=:owner
                AND (expires_at IS NULL OR expires_at>CURRENT_TIMESTAMP)"""),
                {"owner":cls.association_owner(request)}).mappings().all()
        return {(r["source_name"],r["source_role"],r["club_code"]):r["player_id"] for r in rows}

    @classmethod
    def remember_associations(cls, request, players, assignments):
        from app.services.league_file_parser import normalize
        owner = cls.association_owner(request)
        with engine.begin() as c:
            for player in players:
                pid = assignments.get(player["key"])
                if pid is None:
                    continue
                c.execute(text("""INSERT INTO league_simulator_player_associations
                    (owner_key,source_name,source_role,club_code,player_id,expires_at)
                    VALUES (:owner,:name,:role,:club,:pid,
                        CASE WHEN :guest THEN CURRENT_TIMESTAMP+INTERVAL '90 days' ELSE NULL END)
                    ON CONFLICT (owner_key,source_name,source_role,club_code)
                    DO UPDATE SET player_id=EXCLUDED.player_id,confirmed_at=CURRENT_TIMESTAMP,
                        expires_at=EXCLUDED.expires_at"""),
                    {"owner":owner,"name":normalize(player["name"]),"role":player["role"],
                     "club":str(player.get("club_code") or "").upper(),"pid":pid,"guest":owner.startswith("v:")})
            c.execute(text("""DELETE FROM league_simulator_player_associations WHERE ctid IN
                (SELECT ctid FROM league_simulator_player_associations
                 WHERE expires_at<CURRENT_TIMESTAMP LIMIT 100)"""))


    @staticmethod
    def correction_scope(options,match_index=None):
        return "|".join((options.season,str(options.round),options.game_mode,
                         str(options.match_index if match_index is None else match_index)))

    @staticmethod
    def row_signature(player):
        from app.services.league_file_parser import normalize
        value=[normalize(player["name"]),player["role"],player["bench"]]
        return hashlib.sha256(json.dumps(value,ensure_ascii=True).encode()).hexdigest()

    @classmethod
    def file_corrections(cls,request,document,options):
        source_hash=document.get("source_hash")
        if not source_hash:
            return {}
        uid,visitor=cls.owner(request)
        scope=cls.correction_scope(options)
        with engine.connect() as c:
            saved=c.execute(text("""SELECT document->'correction_memory'->:scope AS saved
                FROM league_simulations
                WHERE expires_at>CURRENT_TIMESTAMP AND document->>'source_hash'=:hash
                AND ((:uid IS NOT NULL AND user_id=:uid) OR
                     (:uid IS NULL AND user_id IS NULL AND visitor_hash=:visitor))
                AND document->'correction_memory'->:scope IS NOT NULL
                ORDER BY (document->'correction_memory'->:scope->>'saved_at')::numeric DESC LIMIT 1"""),
                {"scope":scope,"hash":source_hash,"uid":uid,"visitor":visitor}).scalar()
        if not saved:
            return {}
        fixture=document["fixtures"][options.match_index]
        signatures={p["key"]:cls.row_signature(p) for side in ("home","away") for p in fixture[side]["players"]}
        valid={key for key,signature in saved.get("signatures",{}).items() if signatures.get(key)==signature}
        result={kind:{k:v for k,v in saved.get(kind,{}).items() if k in valid}
                for kind in ("assignments","corrections")}
        # A team correction is tied to the full original team, guarding OCR row shifts.
        team_signatures={str(fixture["index"])+"-"+side:hashlib.sha256(
            json.dumps([cls.row_signature(p) for p in fixture[side]["players"]]).encode()).hexdigest()
            for side in ("home","away")}
        result["team_corrections"]={k:v for k,v in saved.get("team_corrections",{}).items()
                                   if team_signatures.get(k)==saved.get("team_signatures",{}).get(k)}
        return result

    @classmethod
    def remember_file_corrections(cls,request,key,document,options):
        if not document.get("source_hash"):
            return
        fixture=document["fixtures"][options.match_index]
        players={p["key"]:p for side in ("home","away") for p in fixture[side]["players"]}
        corrections={k:v.model_dump(exclude_unset=True) for k,v in options.corrections.items()
                     if k in players and v.source_confirmed}
        assignments={k:v for k,v in options.assignments.items() if k in players}
        team_keys={str(fixture["index"])+"-"+side for side in ("home","away")}
        teams={k:v.model_dump(exclude_unset=True) for k,v in options.team_corrections.items() if k in team_keys}
        if not(corrections or assignments or teams):
            return
        previous=cls.file_corrections(request,document,options)
        saved={"saved_at":time.time(),"signatures":{k:cls.row_signature(v) for k,v in players.items()},
               "team_signatures":{str(fixture["index"])+"-"+side:hashlib.sha256(
                   json.dumps([cls.row_signature(p) for p in fixture[side]["players"]]).encode()).hexdigest()
                   for side in ("home","away")}}
        for kind,new in (("assignments",assignments),("corrections",corrections),("team_corrections",teams)):
            old=previous.get(kind,{})
            saved[kind]={**old,**new} if kind=="assignments" else {
                k:{**old.get(k,{}),**new.get(k,{})} for k in old.keys()|new.keys()}
        uid,visitor=cls.owner(request)
        scope=cls.correction_scope(options)
        with engine.begin() as c:
            current=c.execute(text("""SELECT document FROM league_simulations
                WHERE id=:key AND expires_at>CURRENT_TIMESTAMP
                AND ((:uid IS NOT NULL AND user_id=:uid) OR
                     (:uid IS NULL AND user_id IS NULL AND visitor_hash=:visitor)) FOR UPDATE"""),
                {"key":key,"uid":uid,"visitor":visitor}).scalar()
            if current is None:
                raise HTTPException(404,"Caricamento non trovato o scaduto.")
            memory=current.get("correction_memory",{})
            memory[scope]=saved
            memory=dict(sorted(memory.items(),key=lambda item:item[1]["saved_at"],reverse=True)[:80])
            c.execute(text("""UPDATE league_simulations
                SET document=jsonb_set(document,'{correction_memory}',CAST(:memory AS jsonb)) WHERE id=:key"""),
                {"key":key,"memory":json.dumps(memory)})

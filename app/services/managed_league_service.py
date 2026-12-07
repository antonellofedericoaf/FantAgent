
"""League membership, commissioner controls and reviewed roster imports."""
import hashlib
import secrets
from app.services.managed_league_common import *
from app.services.managed_league_models import CreateLeague
from app.services.league_roster_parser import parse_rosters
from app.services.league_file_parser import normalize
from app.services.league_player_matcher import suggest

class ManagedLeagueService:
    @staticmethod
    def list(user):
        with engine.connect() as c:
            return rows(c,"""SELECT l.id,l.name,l.admin_user_id,s.id AS season_id,s.season,s.status,
                count(t.id) AS teams FROM leagues l LEFT JOIN league_members m ON m.league_id=l.id AND m.user_id=:u
                JOIN league_seasons s ON s.league_id=l.id LEFT JOIN league_teams t ON t.season_id=s.id
                WHERE (m.user_id=:u OR :admin) GROUP BY l.id,s.id ORDER BY l.created_at DESC,s.season DESC LIMIT 200""",u=user["id"],admin=user.get("role")=="admin")

    @staticmethod
    def create(user,payload:CreateLeague):
        if current_scope.get() and payload.settings.game_mode!="classic":
            fail("I ruoli Mantra Premier non sono ancora disponibili; usa Classic.")
        from app.services.entitlement_service import EntitlementService
        from app.services.plan_settings_service import PlanSettingsService
        lid,sid=uid(),uid()
        with engine.begin() as c:
            run(c,"SELECT pg_advisory_xact_lock(hashtextextended(:k,0))",k="league-create:"+str(user["id"]))
            count=run(c,"SELECT count(*) FROM leagues WHERE admin_user_id=:u",u=user["id"]).scalar_one()
            cap=PlanSettingsService.get()["limits"].get("managed_leagues",1)
            if user.get("role")!="admin" and not EntitlementService.is_premium(user) and count>=cap:
                fail("Hai raggiunto il numero di leghe amministrabili nel piano Basic.",403)
            run(c,"INSERT INTO leagues(id,name,admin_user_id,invite_code) VALUES(:i,:n,:u,:v)",
                i=lid,n=payload.name.strip(),u=user["id"],v=secrets.token_urlsafe(24))
            run(c,"INSERT INTO league_members(league_id,user_id,role) VALUES(:l,:u,'commissioner')",l=lid,u=user["id"])
            run(c,"""INSERT INTO league_seasons(id,league_id,season,max_teams,initial_budget,settings)
                VALUES(:i,:l,:s,:m,:b,CAST(:j AS jsonb))""",
                i=sid,l=lid,s=payload.season,m=payload.max_teams,b=payload.budget,j=payload.settings.model_dump_json())
        return {"id":lid,"season_id":sid}

    @staticmethod
    def create_season(lid,user,payload):
        if current_scope.get() and payload.settings.game_mode!="classic":
            fail("I ruoli Mantra Premier non sono ancora disponibili; usa Classic.")
        with engine.begin() as c:
            member(c,lid,user,admin=True)
            run(c,"SELECT pg_advisory_xact_lock(hashtextextended(:k,0))",k="league-season:"+lid)
            if one(c,"SELECT id FROM league_seasons WHERE league_id=:l AND season=:s",l=lid,s=payload.season):
                fail("Questa stagione esiste già nella lega.",409)
            sid=uid()
            run(c,"""INSERT INTO league_seasons(id,league_id,season,max_teams,initial_budget,settings)
                VALUES(:i,:l,:s,:m,:b,CAST(:j AS jsonb))""",
                i=sid,l=lid,s=payload.season,m=payload.max_teams,b=payload.budget,j=payload.settings.model_dump_json())
        return {"id":lid,"season_id":sid}

    @staticmethod
    def join(user,invite):
        with engine.begin() as c:
            l=one(c,"SELECT id FROM leagues WHERE invite_code=:v",v=invite)
            if not l:
                fail("Codice invito non valido.",404)
            run(c,"INSERT INTO league_members(league_id,user_id) VALUES(:l,:u) ON CONFLICT DO NOTHING",l=l["id"],u=user["id"])
            return l

    @staticmethod
    def view(lid,sid,user):
        from app.services.managed_league_results import standings
        with engine.begin() as c:
            l,s=season(c,lid,sid,user,lock=True)
            from app.services.managed_league_lineups import freeze_due
            freeze_due(c,sid)
            teams=rows(c,"""SELECT t.*,u.display_name AS assigned_name,u.email AS assigned_email FROM league_teams t
                LEFT JOIN saas_users u ON u.id=t.user_id WHERE t.season_id=:s ORDER BY t.team_name""",s=sid)
            administrator=l["admin_user_id"]==user["id"] or user.get("role")=="admin"
            if not administrator:
                l.pop("invite_code",None)
                for team in teams:
                    team.pop("assigned_email",None)
            invitations=rows(c,"""SELECT * FROM league_team_invitations WHERE season_id=:s
                AND status='PENDING' ORDER BY created_at DESC LIMIT 100""",s=sid) if administrator else []
            if administrator:
                from app.services.league_team_assignment_service import token_for
                for invitation in invitations:
                    invitation["token"]=token_for(invitation)
            roster=rosters(c,sid)
            competitions=rows(c,"SELECT * FROM league_competitions WHERE season_id=:s ORDER BY id",s=sid)
            for competition in competitions:
                competition["rounds"]=rows(c,"SELECT * FROM league_rounds WHERE competition_id=:i ORDER BY ordinal",i=competition["id"])
                for r in competition["rounds"]:
                    r.pop("roster_snapshot",None)
                    r["matches"]=rows(c,"SELECT * FROM league_matches WHERE round_id=:r ORDER BY id",r=r["id"])
                competition["standings"]=standings(c,competition["id"])
            from app.services.managed_league_readiness import calculation_statuses,round_status
            readiness=calculation_statuses(c,s["season"],{r["real_round"] for cp in competitions for r in cp["rounds"]})
            for cp in competitions:
                for r in cp["rounds"]:
                    r["calculation_status"]=round_status(readiness[r["real_round"]],r["rules"],r["deadline"])
            claims=rows(c,"""SELECT cl.*,u.email,t.team_name FROM league_team_claims cl
                JOIN league_teams t ON t.id=cl.team_id JOIN saas_users u ON u.id=cl.user_id
                WHERE t.season_id=:s AND cl.status='PENDING'""",s=sid) if administrator else []
            own_claims=rows(c,"""SELECT cl.id,cl.team_id,cl.status FROM league_team_claims cl
                JOIN league_teams t ON t.id=cl.team_id WHERE t.season_id=:s AND cl.user_id=:u AND cl.status='PENDING'""",
                s=sid,u=user["id"])
            trades=rows(c,"SELECT * FROM league_trades WHERE season_id=:s ORDER BY created_at DESC LIMIT 100",s=sid)
            movements=rows(c,"SELECT * FROM league_market_logs WHERE season_id=:s ORDER BY id DESC LIMIT 100",s=sid)
        return {"league":l,"season":s,"teams":teams,"rosters":roster,"competitions":competitions,
            "claims":claims,"own_claims":own_claims,"team_invitations":invitations,"trades":trades,"movements":movements,"commissioner":administrator,"user_id":user["id"]}

    @staticmethod
    def settings(lid,sid,user,settings,revision,market_only=False):
        if current_scope.get() and settings.game_mode!="classic":
            fail("I ruoli Mantra Premier non sono ancora disponibili; usa Classic.")
        with engine.begin() as c:
            _,s=season(c,lid,sid,user,admin=True,lock=True)
            if s["status"]=="ARCHIVED":
                fail("La stagione è archiviata.",409)
            if revision!=s["revision"]:
                fail("Impostazioni cambiate. Ricarica.",409)
            new=settings.model_dump()
            if new["roster_mode"]!=s["settings"].get("roster_mode","exclusive"):
                fail("Scegli il tipo di rosa alla creazione della lega: non è modificabile in seguito.")
            if s["status"]!="DRAFT" and new["game_mode"]!=s["settings"]["game_mode"]:
                fail("La modalità non può cambiare dopo l'importazione.")
            if one(c,"SELECT id FROM league_competitions WHERE season_id=:s AND type='PUNTI_TOTALI'",s=sid):
                mods=new["modifiers"]
                if mods["midfield"]["enabled"] or any(v.get("enabled") and v.get("target")=="opponent" for v in mods.values() if isinstance(v,dict)):
                    fail("La competizione a punti totali non ammette modificatori basati su un avversario.")
            from app.services.managed_league_lineups import freeze_due
            freeze_due(c,sid)
            run(c,"UPDATE league_seasons SET settings=CAST(:j AS jsonb),revision=revision+1 WHERE id=:s",j=dump(new),s=sid)
            # Started rounds retain their frozen rules; future rounds use the new revision.
            run(c,"""UPDATE league_rounds SET rules=CAST(:j AS jsonb) WHERE locked_at IS NULL
                AND competition_id IN(SELECT id FROM league_competitions WHERE season_id=:s)""",j=dump(new),s=sid)
            log(c,sid,user,"REGOLE","Aggiornate le regole per le giornate future",{"before":s["settings"],"after":new})

    @staticmethod
    def preview(lid,sid,user,data,filename):
        with engine.connect() as c:
            _,s=season(c,lid,sid,user,admin=True)
            if s["settings"].get("roster_mode")=="listone":
                fail("Nelle leghe a listone crea le squadre: ogni partecipante costruisce la propria rosa.")
            if s["status"]!="DRAFT":
                fail("Le rose sono già state confermate. Usa il mercato per modificarle.",409)
        doc=parse_rosters(data,filename,s["settings"]["game_mode"])
        if len(doc["teams"])>s["max_teams"]:
            fail("Il file supera il numero massimo di squadre della lega.")
        candidates=catalogue(s["season"])
        for team in doc["teams"]:
            team["suggested_credits"]=s["initial_budget"]-team["computed_total"]
            for player in team["players"]:
                selected,suggestions=suggest({**player,"mantra_mode":s["settings"]["game_mode"]=="mantra"},candidates)
                if normalize(player["name"])=="terracciano":
                    expected=401 if player["role"]=="P" else 425 if player["role"]=="D" else None
                    target=next((x for x in candidates if x["player_id"]==expected and x["classic_role"].upper()==player["role"]),None)
                    if target and "terracciano" in normalize(target["player"]):
                        selected=expected
                player.update(selected_id=selected,suggestions=suggestions)
        key=uid()
        doc["candidates"]=[{k:x.get(k) for k in ("player_id","player","classic_role","team_code","mantra_roles")} for x in candidates]
        with engine.begin() as c:
            season(c,lid,sid,user,admin=True,lock=True)
            used=run(c,"SELECT count(*) FROM league_roster_imports WHERE season_id=:s AND created_at>now()-interval '1 day'",s=sid).scalar_one()
            if used>=30:
                fail("Hai raggiunto 30 anteprime delle rose in 24 ore per questa stagione.",429)
            run(c,"""INSERT INTO league_roster_imports(id,season_id,actor_id,source_hash,document)
                VALUES(:i,:s,:u,:h,CAST(:j AS jsonb))""",i=key,s=sid,u=user["id"],h=hashlib.sha256(data).hexdigest(),j=dump(doc))
        return {"import_id":key,**doc}

    @staticmethod
    def commit_import(lid,sid,user,key,assignments,balances):
        with engine.begin() as c:
            _,s=season(c,lid,sid,user,admin=True,lock=True)
            if s["settings"].get("roster_mode")=="listone":
                fail("Nelle leghe a listone ogni partecipante costruisce la propria rosa.",409)
            imp=one(c,"SELECT * FROM league_roster_imports WHERE id=:i AND season_id=:s AND actor_id=:u FOR UPDATE",i=key,s=sid,u=user["id"])
            if not imp or imp["expires_at"]<datetime.now(timezone.utc):
                fail("Anteprima scaduta: ricarica il file.",404)
            if imp["committed_at"]:
                return {"imported":True,"already_committed":True}
            if s["status"]!="DRAFT" or run(c,"SELECT count(*) FROM league_teams WHERE season_id=:s",s=sid).scalar():
                fail("Questa stagione contiene già le rose.",409)
            doc=imp["document"]; candidates={p["player_id"]:p for p in doc["candidates"]}
            keys={p["key"] for t in doc["teams"] for p in t["players"]}
            if set(assignments)-keys or set(balances)!=set(str(i) for i in range(len(doc["teams"]))):
                fail("Conferma gli abbinamenti e i crediti reali di tutte le squadre.")
            used=set()
            for ti,team in enumerate(doc["teams"]):
                resolved=[]
                for p in team["players"]:
                    pid=assignments.get(p["key"],p["selected_id"])
                    candidate=candidates.get(pid)
                    incompatible=not candidate or ((str(candidate["classic_role"]).upper()!=p["role"]) if s["settings"]["game_mode"]=="classic" else ((str(candidate["classic_role"]).upper()=="P")!=(p["role"]=="P")))
                    if incompatible or pid in used:
                        fail("Calciatore non associato, ruolo incoerente o doppia assegnazione: "+p["name"])
                    used.add(pid)
                    resolved.append({**p,"player_id":pid,"mantra_roles":p.get("mantra_roles") or candidate.get("mantra_roles")})
                validate_roster(resolved,s["settings"]["game_mode"])
                cash=balances[str(ti)]
                if type(cash) is not int or not 0<=cash<=1000000000:
                    fail("I crediti residui devono essere interi non negativi.")
                tid=uid()
                run(c,"""INSERT INTO league_teams(id,league_id,season_id,team_name,name_key,credits)
                    VALUES(:i,:l,:s,:n,:k,:b)""",i=tid,l=lid,s=sid,n=team["name"],k=normalize(team["name"]),b=cash)
                for p in resolved:
                    run(c,"""INSERT INTO league_rosters(league_id,season_id,team_id,player_id,role,mantra_roles,purchase_price)
                        VALUES(:l,:s,:t,:p,:r,:m,:v)""",l=lid,s=sid,t=tid,p=p["player_id"],r=p["role"],m="/".join(p["mantra_roles"]) if isinstance(p.get("mantra_roles"),list) else p.get("mantra_roles"),v=p["price"])
                movement=log(c,sid,user,"IMPORTAZIONE","Importata la rosa di "+team["name"],{"team_id":tid,"spent":team["computed_total"],"confirmed_balance":cash})
                run(c,"INSERT INTO league_credit_ledger(team_id,movement_id,amount,balance_after) VALUES(:t,:m,:b,:b)",t=tid,m=movement,b=cash)
            run(c,"UPDATE league_seasons SET status='ACTIVE' WHERE id=:s",s=sid)
            run(c,"UPDATE league_roster_imports SET committed_at=now() WHERE id=:i",i=key)
        return {"imported":True,"teams":len(doc["teams"]),"players":len(used)}

    @staticmethod
    def claim(lid,sid,user,tid):
        with engine.begin() as c:
            season(c,lid,sid,user,lock=True)
            t=one(c,"SELECT * FROM league_teams WHERE id=:t AND season_id=:s",t=tid,s=sid)
            if not t or t["user_id"] is not None:
                fail("Squadra non disponibile.",409)
            if one(c,"SELECT id FROM league_teams WHERE season_id=:s AND user_id=:u",s=sid,u=user["id"]):
                fail("Hai già una squadra in questa stagione.",409)
            run(c,"""INSERT INTO league_team_claims(id,team_id,user_id) VALUES(:i,:t,:u)
                ON CONFLICT(team_id,user_id) WHERE status='PENDING' DO NOTHING""",i=uid(),t=tid,u=user["id"])
            claim=one(c,"SELECT id FROM league_team_claims WHERE team_id=:t AND user_id=:u AND status='PENDING'",t=tid,u=user["id"])
        return {"requested":True,"request_id":claim["id"],"status":"PENDING"}

    @staticmethod
    def resolve_claim(lid,sid,user,key,accept):
        with engine.begin() as c:
            season(c,lid,sid,user,admin=True,lock=True)
            claim=one(c,"""SELECT cl.*,t.season_id FROM league_team_claims cl JOIN league_teams t ON t.id=cl.team_id
                WHERE cl.id=:i AND t.season_id=:s FOR UPDATE OF cl,t""",i=key,s=sid)
            if not claim or claim["status"]!="PENDING":
                fail("Richiesta non disponibile.",409)
            if accept:
                if one(c,"SELECT id FROM league_teams WHERE season_id=:s AND user_id=:u",s=sid,u=claim["user_id"]):
                    fail("Il partecipante ha già una squadra.",409)
                from app.services.league_team_assignment_service import apply_assignment
                team=one(c,"SELECT * FROM league_teams WHERE id=:t AND season_id=:s FOR UPDATE",t=claim["team_id"],s=sid)
                if not team or team["user_id"] is not None:
                    fail("Squadra già assegnata.",409)
                apply_assignment(c,sid,team,claim["user_id"],user,"Richiesta approvata dall'amministratore")
            run(c,"UPDATE league_team_claims SET status=:a,resolved_at=now() WHERE id=:i",a="ACCEPTED" if accept else "REJECTED",i=key)
            log(c,sid,user,"ASSEGNAZIONE","Gestita richiesta di assegnazione squadra",{"claim_id":key,"accepted":accept})

"""Explicit, idempotent development fixtures requested by the site owner. Sends no email."""
import io,json,os,random,sys
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from sqlalchemy import text
from openpyxl import Workbook
from app.database.connection import engine as public_engine
from app.services.t90_league_scope import LeagueScope,current_scope,require_scope_storage
from app.services.managed_league_common import engine,rows,one,run,log,credit
from app.services.managed_league_models import CreateLeague,LeagueSettings,Lineup
from app.services.managed_league_service import ManagedLeagueService as Leagues
from app.services.managed_league_lineups import ManagedLeagueLineups as Lineups
from app.services.league_listone_service import LeagueListoneService as Listone
from app.services.t90_premier_game_service import premier_catalogue,sync_premier_storage
from app.services.t90_quotation_service import T90QuotationService
from app.services.clerk_auth_service import ClerkAuthService
COUNTS={"P":3,"D":8,"C":8,"A":6}
NAMES=["North Stars","Purple Lions","City Falcons","Royal Foxes","West Rovers",
       "United Owls","Red Dragons","Blue Sharks","Green Wolves","Golden Eagles"]


def test_users():
    from dotenv import load_dotenv
    from clerk_backend_api import Clerk
    from clerk_backend_api.models.createuserop import EmailAddressIdentificationStatus
    load_dotenv()
    secret=os.getenv("CLERK_SECRET_KEY","")
    if not secret.startswith("sk_test_"):
        raise RuntimeError("Il seed utenti è consentito solo su un'istanza Clerk di test.")
    client=Clerk(bearer_auth=secret,timeout_ms=20000)
    issuer=ClerkAuthService().issuer
    result=[]
    for index in range(1,11):
        email=f"t90premier{index:02d}+clerk_test@example.com"
        found=client.users.list(request={"email_address":[email],"limit":10})
        if len(found)>1:
            raise RuntimeError("Identità Clerk di test non univoca.")
        remote=found[0] if found else client.users.create(
            username=f"t90premier{index:02d}",email_address=[email],email_address_identification_status=[EmailAddressIdentificationStatus.VERIFIED],
            first_name="Premier Test",last_name=f"{index:02d}",skip_password_requirement=True,
            private_metadata={"purpose":"t90_premier_test_leagues"})
        with public_engine.begin() as c:
            user=c.execute(text("SELECT id,role,is_superuser FROM saas_users WHERE lower(email)=:email FOR UPDATE"),{"email":email}).mappings().first()
            if user:
                if user["role"]!="user" or user["is_superuser"]:
                    raise RuntimeError("L'account di test esistente ha privilegi incompatibili.")
                uid=user["id"]
            else:
                uid=c.execute(text("""INSERT INTO saas_users(email,display_name,password_hash,role,plan,status,email_verified_at)
                    VALUES(:email,:name,NULL,'user',:plan,'active',now()) RETURNING id"""),
                    {"email":email,"username":f"t90premier{index:02d}","name":f"Premier Test {index:02d}","plan":"premium" if index==1 else "basic"}).scalar_one()
            identity=c.execute(text("""SELECT user_id FROM user_auth_identities
                WHERE provider='clerk' AND issuer=:issuer AND subject=:subject"""),
                {"issuer":issuer,"subject":remote.id}).scalar()
            if identity is not None and identity!=uid:
                raise RuntimeError("Identità Clerk già collegata a un altro account.")
            c.execute(text("""INSERT INTO user_auth_identities(provider,issuer,subject,user_id)
                VALUES('clerk',:issuer,:subject,:uid) ON CONFLICT DO NOTHING"""),
                {"issuer":issuer,"subject":remote.id,"uid":uid})
        result.append({"id":uid,"email":email,"username":f"t90premier{index:02d}","name":f"Premier Test {index:02d}","league_admin":index==1})
        print(json.dumps({"stage":"test_user","index":index,"created_or_reused":True}),flush=True)
    return result


def auction_rosters(candidates):
    rng=random.Random(20261207)
    pools={r:[p for p in candidates if p["classic_role"]==r] for r in COUNTS}
    for pool in pools.values():rng.shuffle(pool)
    result=[]
    for index in range(10):
        roster=[{**p,"role":r} for r,count in COUNTS.items() for p in pools[r][index*count:(index+1)*count]]
        weights=[rng.uniform(.4,1.8)*{"P":8,"D":10,"C":20,"A":40}[p["role"]] for p in roster]
        target=rng.randint(870,990)
        prices=[max(1,int(w/sum(weights)*target)) for w in weights]
        prices[-1]+=target-sum(prices)
        result.append([{**p,"cost":cost} for p,cost in zip(roster,prices)])
    return result


def listone_rosters(candidates,quotes):
    result=[];used=set()
    by_id={q["player_id"]:q for q in quotes if q["price"] is not None}
    for index in range(10):
        rng=random.Random(2026120700+index)
        selected=[]
        for role,count in COUNTS.items():
            pool=[p for p in candidates if p["classic_role"]==role and p["player_id"] in by_id]
            pool.sort(key=lambda p:(by_id[p["player_id"]]["price"],rng.random()))
            selected.extend(pool[:count])
        for _ in range(1500):
            old=rng.choice(selected)
            pool=[p for p in candidates if p["classic_role"]==old["classic_role"] and p["player_id"] in by_id
                  and p["player_id"] not in {x["player_id"] for x in selected}]
            incoming=rng.choice(pool)
            oldq,newq=by_id[old["player_id"]],by_id[incoming["player_id"]]
            total=sum(by_id[p["player_id"]]["price"] for p in selected)-oldq["price"]+newq["price"]
            if total<=250 and (newq["minutes"]>oldq["minutes"] or newq["price"]>oldq["price"]):
                selected[selected.index(old)]=incoming
        key=tuple(sorted(p["player_id"] for p in selected))
        if key in used:raise RuntimeError("Rose listone duplicate.")
        used.add(key)
        result.append([{**p,"role":p["classic_role"],"cost":by_id[p["player_id"]]["price"]} for p in selected])
    return result


def workbook(rosters):
    book=Workbook();sheet=book.active
    sheet.append([v for index in range(10) for v in [NAMES[index],"costo",None]])
    for n in range(25):
        sheet.append([v for roster in rosters for v in [roster[n]["player"],roster[n]["cost"],None]])
    sheet.append([v for roster in rosters for v in ["totale",sum(p["cost"] for p in roster),None]])
    stream=io.BytesIO();book.save(stream);book.close();return stream.getvalue()


def seed_league(mode,users,rosters):
    owner={"id":users[0]["id"],"role":"user","plan":"premium","status":"active"}
    league_name="TEST Premier · "+("Asta 1000" if mode=="exclusive" else "Listone 250")
    budget=1000 if mode=="exclusive" else 250
    with engine.connect() as c:
        existing=one(c,"SELECT l.id,s.id AS season_id FROM leagues l JOIN league_seasons s ON s.league_id=l.id WHERE l.name=:n AND l.admin_user_id=:u AND s.season='2026-2027'",n=league_name,u=owner["id"])
    if existing:
        with engine.connect() as c:
            teams=run(c,"SELECT count(*) FROM league_teams WHERE season_id=:s",s=existing["season_id"]).scalar()
            rounds=rows(c,"SELECT r.real_round FROM league_rounds r JOIN league_competitions cp ON cp.id=r.competition_id WHERE cp.season_id=:s ORDER BY r.ordinal",s=existing["season_id"])
        return {**existing,"name":league_name,"mode":mode,"budget":budget,"teams":teams,"reused":True,
                "rounds":[r["real_round"] for r in rounds],
                "url":f"/T90Leagues?competition=premier-league&view=rosters&league={existing['id']}&season_id={existing['season_id']}"}
    created=Leagues.create(owner,CreateLeague(name=league_name,season="2026-2027",max_teams=10,budget=budget,
        settings=LeagueSettings(roster_mode=mode,weekly_change_limit=25)))
    lid,sid=created["id"],created["season_id"]
    if mode=="exclusive":
        preview=Leagues.preview(lid,sid,owner,workbook(rosters),"premier-test-asta.xlsx")
        Leagues.commit_import(lid,sid,owner,preview["import_id"],
            {f"{t}:{p}":rosters[t][p]["player_id"] for t in range(10) for p in range(25)},
            {str(t):budget-sum(p["cost"] for p in rosters[t]) for t in range(10)})
    else:
        for index in range(10):Listone.create_team(lid,sid,owner,NAMES[index])
        with engine.begin() as c:
            for index in range(10):
                tid=one(c,"SELECT id FROM league_teams WHERE season_id=:s AND team_name=:n",s=sid,n=NAMES[index])["id"]
                for p in rosters[index]:
                    run(c,"""INSERT INTO league_rosters(league_id,season_id,team_id,player_id,role,mantra_roles,purchase_price)
                        VALUES(:l,:s,:t,:p,:r,'',:v)""",l=lid,s=sid,t=tid,p=p["player_id"],r=p["role"],v=p["cost"])
                movement=log(c,sid,owner,"TEST_BOOTSTRAP","Rosa di test precompilata con quotazioni T90 sperimentali",
                    {"team_id":tid,"budget":budget,"model":"t90-price-preview-0.2","simulated":True})
                credit(c,tid,-sum(p["cost"] for p in rosters[index]),movement)
                run(c,"UPDATE league_teams SET roster_status='READY',roster_revision=1 WHERE id=:t",t=tid)
    with engine.connect() as c:
        invite=one(c,"SELECT invite_code FROM leagues WHERE id=:l",l=lid)["invite_code"]
        teams=rows(c,"SELECT * FROM league_teams WHERE season_id=:s ORDER BY name_key",s=sid)
    for index,name in enumerate(NAMES):
        team=next(t for t in teams if t["team_name"]==name)
        member={"id":users[index]["id"],"role":"user","plan":"premium" if index==0 else "basic","status":"active"}
        Leagues.join(member,invite)
        Leagues.claim(lid,sid,member,team["id"])
        with engine.connect() as c:
            claim=one(c,"SELECT id FROM league_team_claims WHERE team_id=:t AND status='PENDING'",t=team["id"])
        Leagues.resolve_claim(lid,sid,owner,claim["id"],True)
    options=Lineups.calendar_options(lid,sid,owner)
    numbers=[r["round"] for r in options["available_rounds"]]
    Lineups.calendar(lid,sid,owner,"Campionato test Premier","SCONTRI_DIRETTI",numbers)
    with engine.connect() as c:
        rid=one(c,"SELECT r.id FROM league_rounds r JOIN league_competitions cp ON cp.id=r.competition_id WHERE cp.season_id=:s ORDER BY r.ordinal LIMIT 1",s=sid)["id"]
    for index,name in enumerate(NAMES):
        team=next(t for t in teams if t["team_name"]==name);roster=rosters[index]
        starters=[p["player_id"] for role,count in [("P",1),("D",3),("C",4),("A",3)]
                  for p in [x for x in roster if x["role"]==role][:count]]
        bench=[p["player_id"] for p in roster if p["player_id"] not in starters]
        Lineups.save(lid,sid,rid,team["id"],owner,Lineup(formation="3-4-3",starters=starters,bench=bench))
    return {**created,"name":league_name,"mode":mode,"budget":budget,"teams":10,"rounds":numbers,
        "url":f"/T90Leagues?competition=premier-league&view=rosters&league={lid}&season_id={sid}"}


def main():
    users=test_users()
    scope=LeagueScope();token=current_scope.set(scope)
    try:
        with public_engine.connect() as c:require_scope_storage(c,scope)
        sync_premier_storage("2026-2027")
        candidates=premier_catalogue("2026-2027")
        quotes=T90QuotationService("premier-league","2026-2027").listing()["items"]
        leagues=[seed_league("exclusive",users,auction_rosters(candidates)),
                 seed_league("listone",users,listone_rosters(candidates,quotes))]
        report={"users":users,"leagues":leagues,"emails_sent":False,"clerk_test_instance":True}
        path=ROOT/"data/runtime/premier_test_leagues.json";path.write_text(json.dumps(report,indent=2))
        print(json.dumps(report),flush=True)
    finally:current_scope.reset(token)

if __name__=="__main__":
    try:main()
    except Exception as error:
        print(json.dumps({"status":"failed","error_type":type(error).__name__,
                         "message":str(error) if type(error) in (RuntimeError,ValueError) else "Controllare lo stato del seed."}),flush=True)
        raise SystemExit(1) from None


"""Disposable PostgreSQL schema and fixtures for persistent league tests."""
import io,secrets,unittest
from contextlib import ExitStack
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine,text
from app.database.connection import engine as real_engine
from app.services.managed_league_models import CreateLeague,LeagueSettings,Lineup
from app.services.managed_league_common import rows,one,run,dump
from app.services.managed_league_service import ManagedLeagueService as Leagues
from app.services.managed_league_lineups import ManagedLeagueLineups as Lineups
from app.services.league_roster_parser import CLASSIC_ROLES
from app.services.auth_service import AuthService
from app.web.main import app

def counters():
    return dict.fromkeys(("gol_totali","assist_totali","ammonizioni","espulsioni_totali","autogol","rigori_sbagliati","rigori_parati","gol_subiti"),0)

def export_bytes(candidates,team_count=2,changes=None):
    book=Workbook();sheet=book.active;sheet.title="ROSE"
    sheet.append([value for i in range(team_count) for value in ["Team "+str(i),"costo",None]])
    for index in range(25):
        sheet.append([value for ti in range(team_count) for value in [candidates[ti*25+index]["player"],1,None]])
    sheet.append([value for _ in range(team_count) for value in ["totale",25,None]])
    for cell,value in (changes or {}).items():sheet[cell]=value
    stream=io.BytesIO();book.save(stream);book.close();return stream.getvalue()

class ManagedLeagueDatabaseCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema="test_managed_"+secrets.token_hex(6);cls.stack=ExitStack()
        with real_engine.begin() as c:
            c.exec_driver_sql("CREATE SCHEMA "+cls.schema)
            ids=list(c.execute(text("SELECT id FROM players ORDER BY id LIMIT 100")).scalars())
            mids=list(c.execute(text("SELECT id FROM matches ORDER BY id LIMIT 10")).scalars())
        cls.engine=create_engine(real_engine.url,connect_args={"options":"-csearch_path="+cls.schema+",public"})
        cls.addClassCleanup(cls.cleanup)
        cls.stack.enter_context(patch.dict("os.environ",{"AUTH_PROVIDER":"local","AUTH_SECRET":"test-managed-secret-only"}))
        for module in ["managed_league_common","managed_league_service","managed_league_lineups","managed_league_market","managed_league_results","managed_league_insights","vt90_publication_service","auth_service","site_access_service","entitlement_service","plan_settings_service","premium_trial_service","admin_user_service","league_team_assignment_service","league_listone_service","league_listone_windows","managed_league_readiness"]:
            cls.stack.enter_context(patch("app.services."+module+".engine",cls.engine))
        cls.stack.enter_context(patch("app.web.managed_league_routes.engine",cls.engine))
        cls.stack.enter_context(patch("app.services.vt90_service.default_engine",cls.engine))
        cls.stack.enter_context(patch("app.web.main.AnalyticsService.record"))
        with cls.engine.begin() as c:
            for table in ["saas_users","billing_customers","import_workflow_runs"]:
                c.exec_driver_sql("CREATE TABLE "+table+"(LIKE public."+table+" INCLUDING DEFAULTS INCLUDING INDEXES)")
            for table in ["site_access_settings","plan_settings"]:
                c.exec_driver_sql("CREATE TABLE "+table+" AS SELECT * FROM public."+table)
            for migration in getattr(cls,"migration_files",["061_managed_leagues_and_publications.sql","062_managed_league_integrity.sql","065_league_team_invitations.sql","066_listone_leagues.sql"]):
                c.exec_driver_sql(Path("app/database/migrations",migration).read_text())
            for uid,role,plan,status in [(501,"user","basic","active"),(502,"admin","basic","active"),(503,"user","premium","active"),(504,"user","basic","suspended"),(505,"user","basic","active")]:
                run(c,"""INSERT INTO saas_users(id,email,display_name,password_hash,role,plan,status)
                    VALUES(:i,:e,'League test','unused',:r,:p,:s)""",i=uid,e=str(uid)+"@example.invalid",r=role,p=plan,s=status)
        cls.candidates=[{"player_id":pid,"player":"Player "+str(i),"classic_role":CLASSIC_ROLES[i%25],"team_code":"ALP","aliases":[],"mantra_roles":["Por"] if CLASSIC_ROLES[i%25]=="P" else ["Dc"] if CLASSIC_ROLES[i%25]=="D" else ["C"] if CLASSIC_ROLES[i%25]=="C" else ["Pc"]} for i,pid in enumerate(ids)]
        cls.stack.enter_context(patch("app.services.managed_league_service.catalogue",return_value=cls.candidates))
        cls.games=[{"external_id":str(i),"match_id":mid,"round":14,"kickoff":datetime.now(timezone.utc)+timedelta(days=2,hours=i),"status":"NS","home":"Alpha" if i==0 else "Home "+str(i),"away":"Beta" if i==0 else "Away "+str(i),"score":{"home":None,"away":None}} for i,mid in enumerate(mids)]
        for module in ["managed_league_common","managed_league_lineups","managed_league_results","managed_league_insights","managed_league_readiness"]:
            cls.stack.enter_context(patch("app.services."+module+".fixtures",side_effect=lambda c,s,n=None:cls.games if n in (None,14) else []))
        from copy import deepcopy
        cls.initial_games=deepcopy(cls.games)
        cls.stack.enter_context(patch("app.web.managed_league_routes.fixtures",side_effect=lambda c,s,n=None:cls.games))

    @classmethod
    def cleanup(cls):
        cls.stack.close();cls.engine.dispose()
        with real_engine.begin() as c:c.exec_driver_sql("DROP SCHEMA "+cls.schema+" CASCADE")

    def setUp(self):
        from copy import deepcopy
        self.__class__.games=deepcopy(self.__class__.initial_games)
        with self.engine.begin() as c:
            c.exec_driver_sql("TRUNCATE "+self.schema+".leagues CASCADE")
            c.exec_driver_sql("TRUNCATE "+self.schema+".vt90_publications")
            c.exec_driver_sql("TRUNCATE "+self.schema+".import_workflow_runs")
            run(c,"UPDATE site_access_settings SET pages='{}',revision=1")
        self.owner={"id":501,"role":"user","plan":"basic","status":"active"}
        self.other={"id":503,"role":"user","plan":"premium","status":"active"}
        self.outsider={"id":505,"role":"user","plan":"basic","status":"active"}
        self.admin={"id":502,"role":"admin","plan":"basic","status":"active"}
        self.client=TestClient(app);self.addCleanup(self.client.close)
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(501))

    def league(self,team_count=2,settings=None):
        d=Leagues.create(self.owner,CreateLeague(name="League test",season="2026-2027",max_teams=team_count,budget=123,settings=settings or LeagueSettings()))
        self.lid,self.sid=d["id"],d["season_id"]
        self.preview=Leagues.preview(self.lid,self.sid,self.owner,export_bytes(self.candidates,team_count),"rose.xlsx")
        Leagues.commit_import(self.lid,self.sid,self.owner,self.preview["import_id"],{str(t)+":"+str(p):self.candidates[t*25+p]["player_id"] for t in range(team_count) for p in range(25)}, {str(i):98 for i in range(team_count)})
        with self.engine.connect() as c:self.teams=rows(c,"SELECT * FROM league_teams WHERE season_id=:s ORDER BY name_key",s=self.sid)
        return d

    def assign(self):
        with self.engine.connect() as c:invitation=one(c,"SELECT invite_code FROM leagues WHERE id=:i",i=self.lid)["invite_code"]
        Leagues.join(self.other,invitation)
        for t,user in [(self.teams[0],self.owner),(self.teams[1],self.other)]:
            Leagues.claim(self.lid,self.sid,user,t["id"])
            with self.engine.connect() as c:claim=one(c,"SELECT id FROM league_team_claims WHERE team_id=:t",t=t["id"])
            Leagues.resolve_claim(self.lid,self.sid,self.owner,claim["id"],True)

    def calendar(self,kind="SCONTRI_DIRETTI"):
        Lineups.calendar(self.lid,self.sid,self.owner,"Competition",kind,[14])
        with self.engine.connect() as c:self.rid=one(c,"SELECT r.id FROM league_rounds r JOIN league_competitions cp ON cp.id=r.competition_id WHERE cp.season_id=:s",s=self.sid)["id"]

    def lineup(self,team_index=0):
        ids=[p["player_id"] for p in self.candidates[team_index*25:(team_index+1)*25]]
        starters=[ids[i] for i in [0,3,4,5,11,12,13,14,19,20,21]]
        return Lineup(formation="3-4-3",starters=starters,bench=[i for i in ids if i not in starters],captain_id=starters[-1],vice_captain_id=starters[-2])

    def due(self):
        with self.engine.begin() as c:run(c,"UPDATE league_rounds SET deadline=now()-interval '1 minute' WHERE id=:r",r=self.rid)

    def publish_fake(self,revision=1):
        from zoneinfo import ZoneInfo
        local=datetime.now(ZoneInfo("Europe/Rome"))
        tuesday=(local-timedelta(days=(local.weekday()-1)%7)).replace(hour=0,minute=0,second=0,microsecond=0)
        for i,game in enumerate(self.games):
            game["kickoff"]=tuesday-timedelta(hours=12,minutes=-i)
            game["status"]="FT"
        with self.engine.begin() as c:
            run(c,"""INSERT INTO import_workflow_runs(id,season,config,status,stages,started_at,finished_at)
                VALUES('fake-full-refresh','2026-2027',CAST(:cfg AS jsonb),'completed',CAST(:stages AS jsonb),:start,:end)
                ON CONFLICT(id) DO NOTHING""",
                cfg=dump({"sources":["api_football","sofascore","diretta","fantacalcio"]}),
                stages=dump([{"source":key,"status":"completed"} for key in ["api_football","sofascore","diretta","fantacalcio","vt90"]]),
                start=tuesday,end=tuesday+timedelta(seconds=1))
        for i,game in enumerate(self.games):
            with self.engine.begin() as c:
                roster=rows(c,"SELECT r.*,p.name FROM league_rosters r JOIN players p ON p.id=r.player_id WHERE season_id=:s",s=self.sid)
                players={str(p["player_id"]):{"player_id":p["player_id"],"player":p["name"],"appearance":"played","vt90":6+(.5 if revision>1 else 0),"minutes":90,"inputs":counters(),"breakdown":{}} for p in roster} if i==0 else {}
                run(c,"""INSERT INTO vt90_publications(id,match_id,season,round_number,revision,source_fingerprint,model,payload,published_by)
                    VALUES(:id,:mid,'2026-2027',14,:rev,:fp,'test',CAST(:j AS jsonb),502)""",
                    id=secrets.token_hex(12),mid=game["match_id"],rev=revision,fp=str(i)+":"+str(revision),j=dump({"players":players}))

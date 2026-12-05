"""Listone budgets, shared players, quotas and real match transfer windows."""
import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from managed_league_test_support import *
from app.services.managed_league_common import rosters
from app.services.league_listone_service import LeagueListoneService as Listone
from app.services.league_listone_windows import market_window
from app.services.managed_league_market import ManagedLeagueMarket as Market
from app.web.managed_league_routes import ListoneRoster

class ListoneTests(ManagedLeagueDatabaseCase):
    def setUp(self):
        super().setUp()
        with self.engine.begin() as c:run(c,"TRUNCATE league_listone_fixture_windows")
        self.pool=[{"player_id":p["player_id"],"name":p["player"],"role":p["classic_role"],"mantra_roles":p["mantra_roles"],
                    "classic_current":1,"mantra_current":1,"quote_id":1000+i,"team_code":"QA"}
                   for i,p in enumerate(self.candidates)]
        self.patch_pool=patch("app.services.league_listone_service.listed_players",side_effect=lambda *a,**kw:copy.deepcopy(self.pool))
        self.patch_pool.start();self.addCleanup(self.patch_pool.stop)
        self.window_games=copy.deepcopy(self.games)
        self.patch_games=patch("app.services.league_listone_windows.fixtures",side_effect=lambda *a,**kw:self.window_games)
        self.patch_games.start();self.addCleanup(self.patch_games.stop)
        d=Leagues.create(self.owner,CreateLeague(name="Listone test",season="2026-2027",max_teams=3,budget=50,settings=LeagueSettings(roster_mode="listone",weekly_change_limit=2)))
        self.lid,self.sid=d["id"],d["season_id"]
        for name in ["Team 0","Team 1"]:Listone.create_team(self.lid,self.sid,self.owner,name)
        with self.engine.connect() as c:self.teams=rows(c,"SELECT * FROM league_teams WHERE season_id=:s ORDER BY name_key",s=self.sid)
        self.assign()

    def payload(self,ids=None,revision=0,key=None,team=0):
        ids=ids or [p["player_id"] for p in self.pool[:25]]
        current=Listone.view(self.lid,self.sid,self.teams[team]["id"],self.owner if team==0 else self.other)
        changed=set(ids)^{p["player_id"] for p in current["roster"]}
        quotes={str(p["player_id"]):p["quote_id"] for p in self.pool if p["player_id"] in changed}
        return ListoneRoster(player_ids=ids,quotes=quotes,revision=revision,request_key=key or secrets.token_hex(16))

    def save(self,payload,team=0,user=None):
        return Listone.save(self.lid,self.sid,self.teams[team]["id"],user or (self.owner if team==0 else self.other),payload)

    def test_initial_shared_rosters_free_quota_and_idempotency(self):
        p=self.payload();first=self.save(p)
        self.assertEqual(first["credits"],25);self.assertEqual(first["changes"],0)
        self.assertTrue(self.save(p)["unchanged"])
        second=self.save(self.payload(team=1),team=1)
        self.assertEqual(second["credits"],25)
        with self.engine.connect() as c:
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE season_id=:s AND released_at IS NULL",s=self.sid).scalar(),50)
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE exclusive_season_id IS NOT NULL AND season_id=:s",s=self.sid).scalar(),0)
            self.assertEqual(run(c,"SELECT count(*) FROM league_listone_changes").scalar(),0)
        tampered=p.model_copy(update={"revision":1})
        with self.assertRaises(HTTPException):self.save(tampered)

    def test_missing_sale_quote_uses_purchase_price_and_preview_matches_commit(self):
        self.save(self.payload())
        self.pool[0]["classic_current"]=None
        view=Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)
        player=next(p for p in view["players"] if p["player_id"]==self.pool[0]["player_id"])
        self.assertEqual(player["price"],1);self.assertIsNone(player["quote_id"]);self.assertFalse(player["can_buy"])
        ids=[p["player_id"] for p in self.pool[:25]];ids[0]=self.pool[25]["player_id"]
        p=self.payload(ids,revision=1)
        p.quotes[str(self.pool[0]["player_id"])]=None
        result=self.save(p)
        self.assertEqual(result["credits"],25)

    def test_exact_25_roles_budget_and_empty_draft_atomicity(self):
        ids=[p["player_id"] for p in self.pool[:25]];ids[-1]=ids[0]
        with self.assertRaises(HTTPException):self.save(self.payload(ids))
        ids=[p["player_id"] for p in self.pool[:25]];ids[-1]=self.pool[25]["player_id"]
        with self.assertRaises(HTTPException):self.save(self.payload(ids))
        self.pool[0]["classic_current"]=99
        with self.assertRaises(HTTPException):self.save(self.payload())
        with self.engine.connect() as c:
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE season_id=:s",s=self.sid).scalar(),0)
            self.assertEqual(one(c,"SELECT credits,roster_status FROM league_teams WHERE id=:t",t=self.teams[0]["id"]),{"credits":50,"roster_status":"DRAFT"})

    def test_current_sale_price_quota_stale_quote_and_stale_revision(self):
        self.save(self.payload());ids=[p["player_id"] for p in self.pool[:25]]
        self.pool[0]["classic_current"]=10
        ids[0]=self.pool[25]["player_id"]
        p=self.payload(ids,revision=1)
        stale=p.model_copy(update={"quotes":{**p.quotes,str(ids[0]):-1}})
        with self.assertRaises(HTTPException):self.save(stale)
        first=self.save(p);self.assertEqual(first["credits"],34);self.assertEqual(first["changes"],1)
        with self.assertRaises(HTTPException):self.save(p.model_copy(update={"request_key":secrets.token_hex(16)}))
        ids[1]=self.pool[26]["player_id"];self.save(self.payload(ids,revision=2))
        ids[2]=self.pool[27]["player_id"]
        with self.assertRaises(HTTPException) as error:self.save(self.payload(ids,revision=3))
        self.assertIn("Limite",error.exception.detail)
        with self.engine.connect() as c:
            self.assertEqual(one(c,"SELECT used FROM league_listone_changes WHERE team_id=:t",t=self.teams[0]["id"])["used"],2)
            self.assertEqual(len(rosters(c,self.sid,self.teams[0]["id"])),25)

    def test_server_blocks_start_minus_five_and_until_observed_finish_plus_twelve(self):
        self.save(self.payload());ids=[p["player_id"] for p in self.pool[:25]];ids[0]=self.pool[25]["player_id"]
        payload=self.payload(ids,revision=1)
        now=datetime.now(timezone.utc)
        self.window_games[0]["kickoff"]=now+timedelta(minutes=5)
        with patch("app.services.league_listone_windows.utc_now",return_value=now):
            with self.assertRaises(HTTPException):self.save(payload)
        for f in self.window_games:
            f["status"]="FT";f["kickoff"]=now-timedelta(hours=2)
        with patch("app.services.league_listone_windows.utc_now",return_value=now):
            view=Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)
            self.assertFalse(view["window"]["open"])
        with patch("app.services.league_listone_windows.utc_now",return_value=now+timedelta(hours=12)-timedelta(microseconds=1)):
            with self.assertRaises(HTTPException):self.save(payload)
        with patch("app.services.league_listone_windows.utc_now",return_value=now+timedelta(hours=12)):
            self.assertTrue(self.save(payload)["saved"])

    def test_postponed_recovery_never_blocks_market_again(self):
        end=datetime.now(timezone.utc)-timedelta(days=2)
        for f in self.window_games:
            f["status"]="FT";f["kickoff"]=end-timedelta(hours=2)
        self.window_games[-1]["status"]="PST"
        with patch("app.services.league_listone_windows.utc_now",return_value=end):
            Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)
        with patch("app.services.league_listone_windows.utc_now",return_value=end+timedelta(hours=12)):
            self.assertTrue(Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)["window"]["open"])
        recovery=end+timedelta(days=14)
        self.window_games[-1].update(status="NS",kickoff=recovery)
        with patch("app.services.league_listone_windows.utc_now",return_value=recovery):
            self.assertTrue(Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)["window"]["open"])

    def test_unknown_completion_incomplete_calendar_and_manual_close_fail_closed(self):
        now=datetime.now(timezone.utc)
        for f in self.window_games:f["kickoff"]=now-timedelta(hours=6)
        self.assertFalse(Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)["window"]["open"])
        self.window_games=self.window_games[:-1]
        for f in self.window_games:f["status"]="FT"
        with patch("app.services.league_listone_windows.utc_now",return_value=now-timedelta(days=2)):
            Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)
        self.assertFalse(Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)["window"]["open"])
        self.window_games=[]
        self.assertFalse(Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)["window"]["open"])

    def test_weekly_quota_resets_for_next_round(self):
        self.save(self.payload());ids=[p["player_id"] for p in self.pool[:25]];ids[0]=self.pool[25]["player_id"]
        self.save(self.payload(ids,revision=1))
        now=datetime.now(timezone.utc)
        for f in self.window_games:f.update(status="FT",kickoff=now-timedelta(days=2))
        with patch("app.services.league_listone_windows.utc_now",return_value=now-timedelta(days=1)):
            Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)
        self.window_games += [{**f,"external_id":"next-"+f["external_id"],"round":15,"status":"NS","kickoff":now+timedelta(days=2)} for f in self.games]
        view=Listone.view(self.lid,self.sid,self.teams[0]["id"],self.owner)
        self.assertEqual(view["window"]["round"],15);self.assertEqual(view["used"],0)

    def test_no_bypass_other_owner_admin_or_exclusive_market(self):
        payload=self.payload()
        for user in [self.other,self.outsider,self.admin,{"id":504,"status":"suspended","role":"user"}]:
            with self.assertRaises(HTTPException):self.save(payload,user=user)
        with self.assertRaises(HTTPException):Listone.create_team(self.lid,self.sid,self.other,"Forbidden")
        with self.assertRaises(HTTPException):Market.replace(self.lid,self.sid,self.owner,self.teams[0]["id"],1,2,3,"x"*20)
        settings=LeagueSettings(roster_mode="listone",market_open=False)
        Leagues.settings(self.lid,self.sid,self.owner,settings,1)
        with self.assertRaises(HTTPException):self.save(payload)

    def test_new_teams_only_before_calendar_and_mode_is_immutable(self):
        self.calendar()
        with self.assertRaises(HTTPException):Listone.create_team(self.lid,self.sid,self.owner,"Late")
        with self.assertRaises(HTTPException):Leagues.settings(self.lid,self.sid,self.owner,LeagueSettings(),1)
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as c:run(c,"UPDATE league_seasons SET settings=jsonb_set(settings,'{roster_mode}','\"exclusive\"') WHERE id=:s",s=self.sid)

    def test_database_guards_empty_draft_and_unique_within_team(self):
        self.save(self.payload())
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as c:
                run(c,"""INSERT INTO league_rosters(league_id,season_id,team_id,player_id,role,purchase_price)
                    VALUES(:l,:s,:t,:p,'P',1)""",l=self.lid,s=self.sid,t=self.teams[1]["id"],p=self.pool[0]["player_id"])
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as c:
                run(c,"""INSERT INTO league_rosters(league_id,season_id,team_id,player_id,role,purchase_price)
                    VALUES(:l,:s,:t,:p,'P',1)""",l=self.lid,s=self.sid,t=self.teams[0]["id"],p=self.pool[0]["player_id"])

    def test_concurrent_initial_save_only_debits_once(self):
        payload=self.payload()
        def work(_):
            try:return self.save(payload)
            except HTTPException as error:return {"error":error.status_code}
        with ThreadPoolExecutor(max_workers=2) as executor:results=list(executor.map(work,[0,1]))
        self.assertTrue(all(r.get("saved") for r in results))
        self.assertEqual(sum(bool(r.get("unchanged")) for r in results),1)
        with self.engine.connect() as c:self.assertEqual(one(c,"SELECT credits FROM league_teams WHERE id=:t",t=self.teams[0]["id"])["credits"],25)

    def test_http_basic_premium_admin_guest_and_suspended(self):
        url=f"/api/leagues/{self.lid}/seasons/{self.sid}/teams/{self.teams[0]['id']}/listone"
        self.assertEqual(self.client.get(url).status_code,200)
        for uid,status in [(503,403),(502,403),(504,403)]:
            self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
            self.assertEqual(self.client.get(url).status_code,status)
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(503))
        premium_url=f"/api/leagues/{self.lid}/seasons/{self.sid}/teams/{self.teams[1]['id']}/listone"
        self.assertEqual(self.client.get(premium_url).status_code,200)
        self.client.cookies.clear();self.assertEqual(self.client.get(url).status_code,401)

    def test_future_lineups_cleared_frozen_rosters_preserved(self):
        self.save(self.payload());self.calendar()
        Lineups.save(self.lid,self.sid,self.rid,self.teams[0]["id"],self.owner,self.lineup())
        ids=[p["player_id"] for p in self.pool[:25]];ids[0]=self.pool[25]["player_id"]
        result=self.save(self.payload(ids,revision=1))
        self.assertEqual(result["lineups_cleared"],1)
        with self.engine.connect() as c:self.assertEqual(run(c,"SELECT count(*) FROM league_lineups WHERE round_id=:r",r=self.rid).scalar(),0)
        self.due()
        from app.services.managed_league_lineups import freeze_due
        with self.engine.begin() as c:freeze_due(c,self.sid)
        ids[1]=self.pool[26]["player_id"];self.save(self.payload(ids,revision=2))
        with self.engine.connect() as c:
            snapshot=one(c,"SELECT roster_snapshot FROM league_rounds WHERE id=:r",r=self.rid)["roster_snapshot"]
            self.assertIn(self.pool[1]["player_id"],[p["player_id"] for p in snapshot[self.teams[0]["id"]]])

class ListoneUpgradeTests(ManagedLeagueDatabaseCase):
    migration_files=["061_managed_leagues_and_publications.sql","062_managed_league_integrity.sql","065_league_team_invitations.sql"]

    def test_upgrade_populated_legacy_league_preserves_ownership_money_calendar_and_lineups(self):
        self.league();self.assign();self.calendar()
        Lineups.save(self.lid,self.sid,self.rid,self.teams[0]["id"],self.owner,self.lineup())
        with self.engine.connect() as c:
            before={table:rows(c,"SELECT * FROM "+table+" ORDER BY id") for table in ["league_teams","league_rosters","league_competitions","league_lineups"]}
        with self.engine.begin() as c:c.exec_driver_sql(Path("app/database/migrations/066_listone_leagues.sql").read_text())
        with self.engine.connect() as c:
            for table,values in before.items():
                after=rows(c,"SELECT * FROM "+table+" ORDER BY id")
                self.assertEqual(values,[{k:r[k] for k in values[0]} for r in after])
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE exclusive_season_id=season_id").scalar(),50)

if __name__=="__main__":unittest.main()

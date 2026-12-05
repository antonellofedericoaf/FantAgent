
"""Import, ownership, deadlines, money and idempotent scoring in disposable leagues."""
import csv,io,unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from fastapi import HTTPException
from openpyxl import load_workbook
from sqlalchemy.exc import IntegrityError
from managed_league_test_support import *
from app.services.managed_league_models import Trade
from app.services.managed_league_lineups import berger,freeze_due
from app.services.managed_league_market import ManagedLeagueMarket as Market
from app.services.managed_league_results import calculate,score_team,standings,goal_count
from app.services.league_roster_parser import parse_rosters

class ManagedLeagueUnitTests(unittest.TestCase):
    def test_berger_even_and_odd(self):
        for size in (2,3,4,7,10,16,63,64):
            pairs=[]
            for rnd in berger(list(range(1,size+1))):
                played=[t for pair in rnd for t in pair if t]
                self.assertEqual(len(played),len(set(played)))
                self.assertEqual(set(played),set(range(1,size+1)))
                pairs.extend(tuple(sorted((a,b))) for a,b in rnd if b)
            self.assertEqual(len(pairs),size*(size-1)//2)
            self.assertEqual(len(pairs),len(set(pairs)))

    def test_finite_single_vote_and_thresholds(self):
        for kwargs in ({"goal":float("nan")},{"goal_interval":0},{"vote_type":"calibrated"},{"max_substitutions":12},{"allowed_formations":["3-3-4"]}):
            with self.assertRaises(ValueError):LeagueSettings(**kwargs)
        for score,expected in [(65.999,0),(66,1),(69.99,1),(70,2),(74,3)]:
            self.assertEqual(goal_count(score,LeagueSettings().model_dump()),expected)

    def test_confirmed_sv_bench_order_bonus_once_and_missing_blocks(self):
        roster=[{"player_id":i+1,"name":"P"+str(i),"role":role,"player_team":"Alpha"} for i,role in enumerate(CLASSIC_ROLES)]
        starters=[1,4,5,6,12,13,14,15,20,21,22]
        lineup={"formation":"3-4-3","starters":starters,"bench":[r["player_id"] for r in roster if r["player_id"] not in starters],"captain_id":20,"vice_captain_id":21}
        rated={str(r["player_id"]):{"vt90":6,"appearance":"played","inputs":counters(),"minutes":90} for r in roster}
        rated["20"]={"vt90":None,"appearance":"sv","sv_reason":"meno_di_15_minuti_senza_eventi_decisivi"}
        rated["23"]["inputs"]["gol_totali"]=1
        games=[{"publication":{"revision":1,"match_id":1,"payload":{"players":rated}}}]
        result=score_team(lineup,roster,games,LeagueSettings().model_dump())
        self.assertEqual(result["substitutions"][0]["in_key"],"23")
        self.assertEqual(result["subtotal"],69)
        rated["20"]={"vt90":None,"appearance":"unknown"}
        with self.assertRaises(HTTPException):score_team(lineup,roster,games,LeagueSettings().model_dump())

class ManagedLeagueIntegrationTests(ManagedLeagueDatabaseCase):
    def test_import_idempotency_25_roles_variable_teams_and_budget(self):
        self.league(3);doc=Leagues.view(self.lid,self.sid,self.owner)
        self.assertEqual(len(doc["teams"]),3);self.assertEqual(len(doc["rosters"]),75)
        self.assertEqual(doc["season"]["initial_budget"],123)
        again=Leagues.commit_import(self.lid,self.sid,self.owner,self.preview["import_id"],{},{"0":98,"1":98,"2":98})
        self.assertTrue(again["already_committed"])
        with self.assertRaises(HTTPException):Leagues.preview(self.lid,self.sid,self.owner,export_bytes(self.candidates),"x.xlsx")

    def test_invalid_import_rolls_back(self):
        d=Leagues.create(self.owner,CreateLeague(name="Bad",season="2026-2027"));self.lid,self.sid=d["id"],d["season_id"]
        p=Leagues.preview(self.lid,self.sid,self.owner,export_bytes(self.candidates),"x.xlsx")
        duplicate={"0:0":self.candidates[25]["player_id"],"1:0":self.candidates[25]["player_id"]}
        with self.assertRaises(HTTPException):Leagues.commit_import(self.lid,self.sid,self.owner,p["import_id"],duplicate,{"0":0,"1":0})
        with self.engine.connect() as c:self.assertEqual(run(c,"SELECT count(*) FROM league_teams").scalar(),0)

    def test_safe_claim_no_invite_leak_and_idor(self):
        self.league()
        with self.assertRaises(HTTPException):Leagues.view(self.lid,self.sid,self.outsider)
        self.assign();view=Leagues.view(self.lid,self.sid,self.other)
        self.assertNotIn("invite_code",view["league"]);self.assertEqual(view["claims"],[])
        with self.assertRaises(HTTPException):Leagues.claim(self.lid,self.sid,self.other,self.teams[0]["id"])

    def test_http_guest_basic_premium_admin_suspended_and_origin(self):
        self.league();base=f"/api/leagues/{self.lid}/seasons/{self.sid}"
        for user,expected in [(None,401),(501,200),(503,404),(502,200),(504,403)]:
            self.client.cookies.clear()
            if user:self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(user))
            response=self.client.get(base);self.assertEqual(response.status_code,expected,response.text[:300])
        self.client.cookies.clear();self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(501))
        self.assertEqual(self.client.post("/api/leagues",json={"name":"Limit","season":"2026-2027"}).status_code,403)
        self.assertEqual(self.client.post("/api/leagues/join",headers={"Origin":"https://evil.invalid"},json={"invite_code":"x"*24}).status_code,403)
        self.assertEqual(self.client.get("/api/admin/vt90-publication/matches?season=2026-2027&round=13").status_code,403)

    def test_deadline_ownership_revision_and_frozen_roster(self):
        self.league();self.assign();self.calendar();tid=self.teams[0]["id"]
        Lineups.save(self.lid,self.sid,self.rid,tid,self.owner,self.lineup())
        for user in [self.other,self.owner]:
            with self.assertRaises(HTTPException):Lineups.save(self.lid,self.sid,self.rid,tid,user,self.lineup())
        self.due()
        with self.engine.begin() as c:
            freeze_due(c,self.sid);frozen=one(c,"SELECT roster_snapshot FROM league_rounds WHERE id=:r",r=self.rid)["roster_snapshot"]
        self.assertEqual(len(frozen[tid]),25)
        with self.assertRaises(HTTPException):Lineups.save(self.lid,self.sid,self.rid,tid,self.owner,self.lineup())

    def test_wait_for_publications_and_explicit_recalculation(self):
        self.league();self.assign();self.calendar()
        for i,user in [(0,self.owner),(1,self.other)]:Lineups.save(self.lid,self.sid,self.rid,self.teams[i]["id"],user,self.lineup(i))
        self.due()
        with self.engine.begin() as c,self.assertRaises(HTTPException):calculate(c,self.lid,self.sid,self.rid,self.owner)
        self.publish_fake()
        with self.engine.begin() as c:first=calculate(c,self.lid,self.sid,self.rid,self.owner)
        with self.engine.begin() as c:
            same=calculate(c,self.lid,self.sid,self.rid,self.owner);result=rows(c,"SELECT * FROM league_results")
        self.assertEqual(first["revision"],1);self.assertTrue(same["unchanged"])
        self.assertTrue(all(float(r["points"])==66 for r in result))
        self.publish_fake(2)
        with self.engine.begin() as c:pending=calculate(c,self.lid,self.sid,self.rid,self.owner)
        self.assertTrue(pending["needs_recalculation"])
        with self.engine.begin() as c:
            second=calculate(c,self.lid,self.sid,self.rid,self.owner,True)
            cp=one(c,"SELECT competition_id FROM league_rounds WHERE id=:r",r=self.rid)["competition_id"]
            table=standings(c,cp)
        self.assertEqual(second["revision"],2);self.assertEqual(table[0]["total"],71.5)

    def test_exclusive_market_disabled_and_credit_conservation(self):
        self.league();self.assign();left,right=self.teams[:2]
        proposal=Trade(receiver_team_id=right["id"],offered_player_ids=[self.candidates[3]["player_id"]],requested_player_ids=[self.candidates[28]["player_id"]],offered_credits=7)
        for action in [
            lambda:Market.propose(self.lid,self.sid,left["id"],self.owner,proposal),
            lambda:Market.resolve(self.lid,self.sid,"old-trade",self.owner,"approve"),
            lambda:Market.free_agents(self.lid,self.sid,self.owner)]:
            with self.assertRaises(HTTPException) as error:action()
            self.assertEqual(error.exception.status_code,409)
        with self.engine.connect() as c:
            self.assertEqual(run(c,"SELECT sum(credits) FROM league_teams").scalar(),196)
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE released_at IS NULL").scalar(),50)
            self.assertEqual(run(c,"SELECT count(*) FROM league_trades").scalar(),0)

    def test_direct_sql_cannot_leave_24(self):
        self.league()
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as c:run(c,"UPDATE league_rosters SET released_at=now() WHERE id=(SELECT min(id) FROM league_rosters)")
        with self.engine.connect() as c:self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE released_at IS NULL").scalar(),50)

    def test_concurrent_exclusive_purchases_both_rejected(self):
        self.league();self.assign();incoming=self.candidates[53]
        def buy(index):
            try:return Market.replace(self.lid,self.sid,[self.owner,self.other][index],self.teams[index]["id"],self.candidates[index*25+3]["player_id"],incoming["player_id"],91,"concurrent-market-"+str(index))
            except HTTPException as error:return error.status_code
        with ThreadPoolExecutor(2) as workers:results=list(workers.map(buy,[0,1]))
        self.assertEqual(results,[409,409])
        with self.engine.connect() as c:
            self.assertEqual(run(c,"SELECT count(*) FROM league_rosters WHERE released_at IS NULL").scalar(),50)
            self.assertEqual(run(c,"SELECT sum(credits) FROM league_teams").scalar(),196)

    def test_csv_excel_and_hostile_imports(self):
        content=export_bytes(self.candidates,3);doc=parse_rosters(content,"test.xlsx")
        book=load_workbook(io.BytesIO(content),read_only=True);out=io.StringIO();csv.writer(out,delimiter=";").writerows(book.active.values);book.close()
        self.assertEqual(doc,parse_rosters(out.getvalue().encode(),"test.csv"))
        for changes in [{"B27":24},{"A2":"=1+1"},{"B2":-1},{"A1":"Team 1"},{"A26":None}]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):parse_rosters(export_bytes(self.candidates,changes=changes),"bad.xlsx")


    def test_pending_claim_visible_idempotent_and_other_own_claims_closed(self):
        self.league()
        first=Leagues.claim(self.lid,self.sid,self.owner,self.teams[0]["id"])
        same=Leagues.claim(self.lid,self.sid,self.owner,self.teams[0]["id"])
        second=Leagues.claim(self.lid,self.sid,self.owner,self.teams[1]["id"])
        self.assertEqual(first["request_id"],same["request_id"])
        view=Leagues.view(self.lid,self.sid,self.owner)
        self.assertEqual(len(view["own_claims"]),2)
        Leagues.resolve_claim(self.lid,self.sid,self.owner,second["request_id"],True)
        view=Leagues.view(self.lid,self.sid,self.owner)
        self.assertEqual(view["own_claims"],[])
        self.assertEqual(next(t for t in view["teams"] if t["id"]==self.teams[1]["id"])["user_id"],501)

if __name__=="__main__":unittest.main()

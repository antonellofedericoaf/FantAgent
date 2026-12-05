"""Simulator tests: deterministic math, hostile files, ownership and public snapshots."""
import csv
import io
import json
import secrets
import unittest
import zipfile
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import Workbook
from PIL import Image
from sqlalchemy import create_engine, text

from app.database.connection import engine as real_engine
from app.services.auth_service import AuthService
from app.services.league_file_parser import parse_league_file
from app.services.league_player_matcher import suggest
from app.services.league_simulation_engine import calculate_fixture, goals
from app.services.site_access_service import SiteAccessService
from app.web.main import app


NAMES=["Araldo","Bacco","Cefalo","Dante","Elio","Fosco","Giulio","Hector","Icaro","Jacopo","Kilian","Lorenzo","Mirco","Nereo","Oscar","Piero","Quirino","Rocco","Sandro","Tullio","Umberto","Vasco"]


def export_bytes(two_matches=False):
    workbook=Workbook();sheet=workbook.active
    sheet.append(["Lega test 2026-2027 · Giornata 7"])
    for match in range(2 if two_matches else 1):
        row=[None]*33;row[0]="Casa test "+str(match);row[16]="1-1";row[17]="Ospite test "+str(match);sheet.append(row)
        row=[None]*33;row[0]="Casa test "+str(match);row[17]="Ospite test "+str(match);sheet.append(row)
        row=[None]*33
        for offset in [0,17]:row[offset]="Modulo";row[offset+1]="3-4-3";row[offset+4]="Totale";row[offset+5]=66
        sheet.append(row)
        row=[None]*33
        for offset in [0,17]:
            for i,v in enumerate(["Ruolo","Calciatore",None,"Sq.","V","FV","G","GS","AU","RS","RSb","RP","A","AS","AG","PI"]):row[offset+i]=v
        sheet.append(row)
        roles=["P"]+["D"]*3+["C"]*4+["A"]*3
        for index,role in enumerate(roles):
            row=[None]*33
            for side,offset in enumerate([0,17]):
                row[offset]=role;row[offset+1]=f"{NAMES[side*11+index]} {side*11+index+1}";row[offset+3]="TST";row[offset+4]=6;row[offset+5]=6
            sheet.append(row)
        row=[None]*33;row[0]=row[17]="Panchina";sheet.append(row)
        row=[None]*33;row[0]=row[17]="A";row[1]="Reserve 23";row[18]="Reserve 24"
        for offset in [0,17]:row[offset+3]="TST";row[offset+4]=row[offset+5]=6
        sheet.append(row);sheet.append([])
    stream=io.BytesIO();workbook.save(stream);return stream.getvalue()


def export_with_cells(updates, two_matches=False):
    from openpyxl import load_workbook
    book=load_workbook(io.BytesIO(export_bytes(two_matches)))
    for address,value in updates.items():
        book.active[address]=value
    stream=io.BytesIO();book.save(stream);book.close()
    return stream.getvalue()


def rating_fixture():
    roles=["P"]+["D"]*3+["C"]*4+["A"]*3
    rows=[]
    for pid in range(1,25):
        role=roles[(pid-1)%11] if pid<=22 else "A"
        rows.append({"player_id":pid,"player":f"{NAMES[pid-1]} {pid}" if pid<=22 else f"Reserve {pid}",
                     "listone_name":f"{NAMES[pid-1]} {pid}" if pid<=22 else f"Reserve {pid}",
                     "classic_role":role,"team_code":"TST","vt90":6.5 if pid<=11 else 6,
                     "vt90_calibrated":6.5 if pid<=11 else 6,"provisional":False})
    return rows,{r["player_id"]:r for r in rows}


class SimulatorEngineTests(unittest.TestCase):
    def test_excel_and_semicolon_csv_parse_equally(self):
        content=export_bytes(True)
        doc=parse_league_file(content,"giornata.xlsx")
        self.assertEqual((len(doc["fixtures"]),doc["season_hint"],doc["round_hint"]),(2,"2026-2027",7))
        from openpyxl import load_workbook
        book=load_workbook(io.BytesIO(content),read_only=True,data_only=True)
        target=io.StringIO();writer=csv.writer(target,delimiter=";")
        writer.writerows(book.active.values);book.close()
        other=parse_league_file(("\ufeff"+target.getvalue()).encode(),"giornata.csv")
        self.assertEqual(other["fixtures"],doc["fixtures"])

    def test_module_mismatch_preserves_starters_and_source_in_excel_and_csv(self):
        content=export_with_cells({"S22":"4-3-3"},two_matches=True)
        from openpyxl import load_workbook
        book=load_workbook(io.BytesIO(content),read_only=True)
        target=io.StringIO();csv.writer(target,delimiter=";").writerows(book.active.values);book.close()
        expected=parse_league_file(export_bytes(True),"original.xlsx")
        for payload,name in [(content,"test.xlsx"),(target.getvalue().encode(),"test.csv")]:
            with self.subTest(format=name):
                document=parse_league_file(payload,name)
                self.assertEqual(len(document["fixtures"]),2)
                team=document["fixtures"][1]["away"]
                self.assertEqual(team["formation"],"3-4-3")
                self.assertEqual(team["declared_formation"],"4-3-3")
                self.assertEqual(team["players"],expected["fixtures"][1]["away"]["players"])
                self.assertEqual(team["total"],66)
                self.assertEqual(document["fixtures"][0],expected["fixtures"][0])
                self.assertEqual(document["fixtures"][1]["original_score"],[1,1])

    def test_invalid_starter_roles_and_declared_modules_are_still_rejected(self):
        for cells in [{"A7":"C"},{"A6":"D"},{"A16":None},{"B4":"3-3-4"},{"B4":"3-3-3"}]:
            with self.subTest(cells=cells),self.assertRaises(ValueError):
                parse_league_file(export_with_cells(cells),"test.xlsx")

    def test_module_notice_does_not_disable_original_total_checks(self):
        fixture=parse_league_file(export_with_cells({"B4":"4-3-3"}),"test.xlsx")["fixtures"][0]
        _,ratings=rating_fixture()
        assignments={p["key"]:int(p["name"].split()[-1]) for side in ["home","away"] for p in fixture[side]["players"]}
        rules={"vote_type":"pure","first_goal":66,"goal_interval":4,"max_substitutions":3,"home_advantage":0}
        report=calculate_fixture(fixture,ratings,assignments,rules)
        self.assertTrue(report["complete"])
        self.assertEqual(report["home"]["initial_formation"],"3-4-3")
        self.assertEqual(report["home"]["declared_formation"],"4-3-3")
        self.assertEqual(report["home"]["original_total"],66)
        fixture["home"]["total"]=67
        report=calculate_fixture(fixture,ratings,assignments,rules)
        self.assertFalse(report["complete"])
        self.assertIsNone(report["home"]["simulated_total"])
        self.assertTrue(any("Totale originale" in issue for issue in report["issues"]))

    def test_export_final_module_is_applied_only_after_substitutions(self):
        fixture=parse_league_file(export_with_cells({"B4":"4-3-3","E10":None,"F10":None,"A18":"D"}),"test.xlsx")["fixtures"][0]
        self.assertEqual(fixture["home"]["formation"],"3-4-3")
        _,ratings=rating_fixture();ratings[23]["classic_role"]="D"
        assignments={p["key"]:int(p["name"].split()[-1]) for side in ["home","away"] for p in fixture[side]["players"]}
        rules={"vote_type":"pure","first_goal":66,"goal_interval":4,"max_substitutions":3,"home_advantage":0}
        traditional=calculate_fixture(fixture,ratings,assignments,rules)
        self.assertFalse(traditional["complete"])
        self.assertEqual(traditional["home"]["original_total"],60)
        hybrid=calculate_fixture(fixture,ratings,assignments,{**rules,"substitution_mode":"hybrid"})
        self.assertTrue(hybrid["complete"],hybrid["issues"])
        self.assertEqual(hybrid["home"]["original_total"],66)
        self.assertEqual(hybrid["home"]["initial_formation"],"3-4-3")
        self.assertEqual(hybrid["home"]["formation"],"4-3-3")
        self.assertEqual(hybrid["home"]["declared_formation"],"4-3-3")
        self.assertEqual(len(hybrid["home"]["substitutions"]),1)

    def test_hostile_and_unsupported_files(self):
        for content,name in [(b"not zip","bad.xlsx"),(b"abc","bad.jpeg"),(b"x"*(4*1024*1024+1),"large.csv"),
                             (b"Ruolo;Calciatore;V;FV\nA;Test;NaN;6","bad.csv")]:
            with self.subTest(name=name),self.assertRaises(ValueError):parse_league_file(content,name)
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("xl/worksheets/sheet1.xml",b"x"*(21*1024*1024))
        with self.assertRaises(ValueError):parse_league_file(stream.getvalue(),"bomb.xlsx")

    def test_pure_vote_and_original_bonus_are_counted_once(self):
        fixture=parse_league_file(export_bytes(),"test.xlsx")["fixtures"][0]
        candidates,ratings=rating_fixture()
        fixture["home"]["players"][0].update(vote=6,fantasy_vote=9)
        fixture["home"]["total"]=69
        fixture["original_score"]=[1,1]
        assignments={p["key"]:int(p["name"].split()[-1]) for side in ["home","away"] for p in fixture[side]["players"]}
        rules={"vote_type":"pure","first_goal":66,"goal_interval":4,"max_substitutions":3,"home_advantage":0}
        result=calculate_fixture(fixture,ratings,assignments,rules)
        self.assertTrue(result["complete"])
        self.assertEqual(result["home"]["original_total"],69)
        self.assertEqual(result["home"]["simulated_total"],74.5)
        self.assertEqual(result["home"]["players"][0]["simulated_fantasy"],9.5)
        self.assertTrue(result["outcome_changed"])
        self.assertEqual([goals(v) for v in [65.99,66,69.99,70,73.99,74]],[0,1,1,2,2,3])

    def test_missing_vt90_does_not_trigger_another_substitution(self):
        fixture=parse_league_file(export_bytes(),"test.xlsx")["fixtures"][0]
        _,ratings=rating_fixture();ratings[1]["vt90"]=None
        assignments={p["key"]:int(p["name"].split()[-1]) for side in ["home","away"] for p in fixture[side]["players"]}
        result=calculate_fixture(fixture,ratings,assignments,{"vote_type":"calibrated","first_goal":66,"goal_interval":4,"max_substitutions":3,"home_advantage":0})
        self.assertFalse(result["complete"])
        self.assertIsNone(result["home"]["simulated_total"])
        self.assertEqual(result["home"]["players"][0]["name"],"Araldo 1")
        self.assertEqual(result["home"]["substitutions"],[])

    def test_original_substitution_and_short_team_confirmation(self):
        fixture=parse_league_file(export_bytes(),"test.xlsx")["fixtures"][0]
        fixture["home"]["players"][10].update(vote=None,fantasy_vote=None)
        _,ratings=rating_fixture()
        assignments={p["key"]:int(p["name"].split()[-1]) for side in ["home","away"] for p in fixture[side]["players"]}
        rules={"vote_type":"pure","first_goal":66,"goal_interval":4,"max_substitutions":3,"home_advantage":0}
        result=calculate_fixture(fixture,ratings,assignments,rules)
        self.assertEqual(result["home"]["substitutions"][0]["in"],"Reserve 23")
        self.assertTrue(result["complete"])
        fixture["home"]["players"][-1].update(vote=None,fantasy_vote=None)
        fixture["home"]["total"]=60;fixture["original_score"]=[0,1]
        self.assertTrue(calculate_fixture(fixture,ratings,assignments,rules)["complete"])
        self.assertEqual(len(calculate_fixture(fixture,ratings,assignments,rules)["home"]["players"]),10)
        self.assertTrue(calculate_fixture(fixture,ratings,assignments,{**rules,"allow_short_teams":True})["complete"])

    def test_ambiguous_name_never_auto_assigns(self):
        candidates=[{"player_id":1,"player":"Lautaro Martinez","listone_name":"Martinez L.","classic_role":"A"},
                    {"player_id":2,"player":"Josef Martinez","listone_name":"Martinez J.","classic_role":"A"}]
        self.assertIsNone(suggest({"name":"Martinez","role":"A"},candidates)[0])
        self.assertEqual(suggest({"name":"Martinez L.","role":"A"},candidates)[0],1)


class SimulatorDatabaseCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema="test_simulator_"+secrets.token_hex(6)
        cls.stack=ExitStack()
        with real_engine.begin() as c:c.execute(text("CREATE SCHEMA "+cls.schema))
        cls.engine=create_engine(real_engine.url,connect_args={"options":"-csearch_path="+cls.schema+",public"})
        cls.addClassCleanup(cls.cleanup)
        cls.stack.enter_context(patch.dict("os.environ",{"AUTH_PROVIDER":"local","AUTH_SECRET":"test-simulator-local-secret"}))
        for module in ["app.database.connection","app.services.auth_service","app.services.entitlement_service",
                       "app.services.site_access_service","app.services.premium_trial_service","app.services.admin_user_service","app.services.league_simulation_store"]:
            cls.stack.enter_context(patch(module+".engine",cls.engine))
        cls.stack.enter_context(patch("app.web.main.AnalyticsService.record"))
        cls.stack.enter_context(patch("app.services.league_simulation_service.round_catalogue",side_effect=lambda *a:rating_fixture()))
        with cls.engine.begin() as c:
            for table in ["saas_users","billing_customers","league_simulation_trial_uses"]:
                c.execute(text("CREATE TABLE "+table+" (LIKE public."+table+" INCLUDING DEFAULTS INCLUDING INDEXES)"))
            for migration in ["057_public_access_and_premium_trials.sql","064_admin_user_trials.sql","058_league_simulator.sql","059_simulator_player_associations.sql"]:
                c.exec_driver_sql(Path("app/database/migrations",migration).read_text())
            for uid,role,plan,status in [(501,"user","basic","active"),(502,"admin","basic","active"),
                                         (503,"user","premium","active"),(504,"user","basic","suspended")]:
                c.execute(text("""INSERT INTO saas_users(id,email,display_name,password_hash,role,plan,status)
                    VALUES(:id,:email,'Test simulator','unused',:role,:plan,:status)"""),
                    {"id":uid,"email":str(uid)+"@example.invalid","role":role,"plan":plan,"status":status})

    @classmethod
    def cleanup(cls):
        cls.stack.close();cls.engine.dispose()
        with real_engine.begin() as c:c.execute(text("DROP SCHEMA "+cls.schema+" CASCADE"))

    def setUp(self):
        with self.engine.begin() as c:
            c.execute(text("DELETE FROM league_simulation_trial_uses"))
            c.execute(text("DELETE FROM league_simulator_player_associations"))
            c.execute(text("DELETE FROM league_simulation_shares"));c.execute(text("DELETE FROM league_simulations"))
            c.execute(text("UPDATE site_access_settings SET pages='{}',revision=1 WHERE id=1"))
        self.client=TestClient(app);self.addCleanup(self.client.close)

    def upload(self,client=None):
        client=client or self.client
        response=client.post("/api/league-simulator/upload?filename=test.xlsx",content=export_bytes(True))
        self.assertEqual(response.status_code,201,response.text)
        return response.json()["id"]

    @staticmethod
    def options(**changes):
        return {"season":"2026-2027","round":7,"match_index":0,**changes}

class SimulatorApiTests(SimulatorDatabaseCase):
    def test_excel_module_mismatch_upload_prepare_and_calculate(self):
        response=self.client.post("/api/league-simulator/upload?filename=test.xlsx",
                                  content=export_with_cells({"B4":"4-3-3"},two_matches=True))
        self.assertEqual(response.status_code,201,response.text)
        self.assertEqual(len(response.json()["fixtures"]),2)
        key=response.json()["id"]
        options=self.options(automatic=True)
        prepared=self.client.post(f"/api/league-simulator/{key}/prepare",json=self.options())
        self.assertEqual(prepared.status_code,200,prepared.text)
        self.assertEqual(prepared.json()["fixture"]["home"]["formation"],"3-4-3")
        self.assertEqual(prepared.json()["fixture"]["home"]["declared_formation"],"4-3-3")
        calculated=self.client.post(f"/api/league-simulator/{key}/calculate",json=options)
        self.assertEqual(calculated.status_code,200,calculated.text)
        report=calculated.json()["results"][0]
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual(report["home"]["declared_formation"],"4-3-3")
        self.assertEqual(report["home"]["initial_formation"],"3-4-3")

    def test_anonymous_full_flow_and_explicit_public_snapshot(self):
        key=self.upload()
        r=self.client.post(f"/api/league-simulator/{key}/prepare",json=self.options())
        self.assertEqual(r.status_code,200,r.text)
        r=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options())
        self.assertTrue(r.json()["results"][0]["complete"])
        self.assertTrue(r.json()["results"][0]["home"]["lineup_review"])
        reviewed=self.options(snapshot_token=r.json()["results"][0]["snapshot_token"])
        card=self.client.post(f"/api/league-simulator/{key}/card",json=reviewed)
        self.assertEqual(card.status_code,200,card.text[:100] if card.status_code!=200 else "")
        self.assertEqual(Image.open(io.BytesIO(card.content)).size,(1080,1350))
        story=self.client.post(f"/api/league-simulator/{key}/card?layout=story",json=reviewed)
        self.assertEqual(Image.open(io.BytesIO(story.content)).size,(1080,1920))
        shared=self.client.post(f"/api/league-simulator/{key}/share",json=reviewed)
        self.assertEqual(shared.status_code,201,shared.text)
        duplicate=self.client.post(f"/api/league-simulator/{key}/share",json=reviewed)
        self.assertEqual(shared.json()["url"],duplicate.json()["url"])
        stranger=TestClient(app);self.addCleanup(stranger.close)
        public=stranger.get(shared.json()["url"])
        self.assertEqual(public.status_code,200)
        self.assertIn("og:image",public.text)
        token=shared.json()["url"].split("/")[-1]
        payload=stranger.get("/api/public/simulations/"+token).json()
        self.assertNotIn("fixtures",payload)
        self.assertNotIn("lineup_review",payload["home"])
        self.assertEqual(payload["home"]["name"],"Casa test 0")
        self.assertNotIn("Casa test 1",json.dumps(payload))
        self.assertEqual(stranger.get(shared.json()["card_url"]).status_code,200)

    def test_guests_one_match_and_registered_batch(self):
        key=self.upload()
        first=self.client.post(f"/api/league-simulator/{key}/prepare",json=self.options())
        self.assertEqual(first.status_code,200)
        for endpoint,body in [("prepare",self.options(match_index=1)),("calculate",self.options(all_matches=True))]:
            self.assertEqual(self.client.post(f"/api/league-simulator/{key}/{endpoint}",json=body).status_code,401)
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(501))
        batch=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options(all_matches=True))
        self.assertEqual(batch.status_code,200,batch.text)
        self.assertEqual(len(batch.json()["results"]),2)

    def test_private_import_ownership_and_expiry(self):
        key=self.upload()
        stranger=TestClient(app);self.addCleanup(stranger.close)
        for endpoint in ["prepare","calculate","share","card"]:
            self.assertEqual(stranger.post(f"/api/league-simulator/{key}/{endpoint}",json=self.options()).status_code,404)
        with self.engine.begin() as c:c.execute(text("UPDATE league_simulations SET expires_at=CURRENT_TIMESTAMP-INTERVAL '1 second'"))
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/prepare",json=self.options()).status_code,404)

    def test_settings_roles_suspension_origin_and_upload_limit(self):
        config=SiteAccessService.get();config["pages"]["league-simulator"]={"guest":False,"basic":False,"premium":False}
        SiteAccessService.update(config,{"id":502,"role":"admin"})
        for uid,expected in [(None,401),(501,403),(503,403),(502,201),(504,403)]:
            self.client.cookies.clear()
            if uid:self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
            response=self.client.post("/api/league-simulator/upload?filename=test.xlsx",content=export_bytes())
            self.assertEqual(response.status_code,expected,response.text)
        self.client.cookies.clear()
        with self.engine.begin() as c:c.execute(text("UPDATE site_access_settings SET pages='{}'"))
        self.assertEqual(self.client.post("/api/league-simulator/upload?filename=test.xlsx",content=export_bytes(),
                         headers={"Origin":"https://untrusted.invalid"}).status_code,403)
        for _ in range(5):self.upload()
        self.assertEqual(self.client.post("/api/league-simulator/upload?filename=test.xlsx",content=export_bytes()).status_code,429)

    def test_incomplete_results_cannot_publish_or_download(self):
        key=self.upload()
        missing=self.options(assignments={"0-home-0":None})
        for endpoint in ["share","card"]:
            self.assertEqual(self.client.post(f"/api/league-simulator/{key}/{endpoint}",json=missing).status_code,409)
        invalid=self.options(assignments={"arbitrary-player":1})
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/calculate",json=invalid).status_code,422)

    def test_shared_snapshot_stays_equal_to_reviewed_result(self):
        key=self.upload()
        response=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options())
        report=response.json()["results"][0]
        reviewed=self.options(snapshot_token=report["snapshot_token"])
        with patch("app.services.league_simulation_service.round_catalogue",side_effect=AssertionError("Votes must not be reloaded")):
            shared=self.client.post(f"/api/league-simulator/{key}/share",json=reviewed)
            self.assertEqual(shared.status_code,201,shared.text)
            card=self.client.post(f"/api/league-simulator/{key}/card",json=reviewed)
            self.assertEqual(card.status_code,200)
        wrong={**reviewed,"rules":{"home_advantage":1}}
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/share",json=wrong).status_code,409)
        token=shared.json()["url"].split("/")[-1]
        public=self.client.get("/api/public/simulations/"+token).json()
        self.assertEqual(public["home"]["simulated_total"],report["home"]["simulated_total"])
        self.assertNotIn("snapshot_token",public)
        with self.engine.begin() as c:
            c.execute(text("UPDATE league_simulations SET expires_at=CURRENT_TIMESTAMP-INTERVAL '1 second'"))
        self.assertEqual(self.client.get("/api/public/simulations/"+token).status_code,200)

    def test_incorrect_baseline_or_duplicate_players_cannot_publish(self):
        key=self.upload()
        response=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options(
            rules={"home_advantage":1},assignments={"0-home-1":3}))
        report=response.json()["results"][0]
        self.assertFalse(report["complete"])
        self.assertTrue(any("Totale originale" in issue for issue in report["issues"]))
        self.assertTrue(any("più posti" in issue for issue in report["issues"]))
        reviewed=self.options(rules={"home_advantage":1},assignments={"0-home-1":3},snapshot_token=report["snapshot_token"])
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/share",json=reviewed).status_code,409)


if __name__=="__main__":
    unittest.main()

class SimulatorQuotaTests(SimulatorDatabaseCase):
    def test_basic_three_distinct_simulations_reuploads_and_corrections_are_free(self):
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(501))
        content=export_bytes(True)
        def upload_same_file():
            response=self.client.post("/api/league-simulator/upload?filename=test.xlsx",content=content)
            self.assertEqual(response.status_code,201,response.text)
            return response.json()["id"]
        key=upload_same_file()
        def calculate(key,**changes):
            return self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options(**changes))
        response=calculate(key,all_matches=True)
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["simulation_usage"]["used"],2)
        repeat=calculate(upload_same_file(),all_matches=True)
        self.assertEqual(repeat.status_code,200,repeat.text)
        self.assertEqual(repeat.json()["simulation_usage"]["used"],2)
        one=calculate(key,round=8)
        self.assertEqual(one.status_code,200,one.text)
        self.assertEqual(one.json()["simulation_usage"]["remaining"],0)
        denied=calculate(key,round=9)
        self.assertEqual(denied.status_code,403,denied.text)
        self.assertEqual(denied.json()["detail"]["feature"],"league_simulation")
        allowed=calculate(key,round=8,rules={"home_advantage":1})
        self.assertEqual(allowed.status_code,200,allowed.text)
        self.assertEqual(allowed.json()["simulation_usage"]["used"],3)

    def test_zero_disables_new_basic_trials_but_premium_admin_continue(self):
        from app.services.entitlement_service import EntitlementService
        with patch.object(EntitlementService,"limits",return_value={"league_simulation":0}):
            for uid,status in [(501,403),(503,200),(502,200)]:
                self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
                key=self.upload()
                response=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options())
                self.assertEqual(response.status_code,status,response.text)

    def test_concurrent_calculations_cannot_exceed_basic_allowance(self):
        from concurrent.futures import ThreadPoolExecutor
        from fastapi import HTTPException
        from app.services.league_simulation_store import LeagueSimulationStore
        user={"id":501,"role":"user","plan":"basic","status":"active"}
        with self.engine.begin() as c:
            for index in range(2):
                c.execute(text("INSERT INTO league_simulation_trial_uses VALUES (501,:key,NOW())"),{"key":"prior-"+str(index)})
                c.execute(text("INSERT INTO league_simulations(id,user_id,document) VALUES (:id,501,'{}')"),{"id":"parallel-"+str(index)})
        def calculate(index):
            try:
                LeagueSimulationStore.remember("parallel-"+str(index),[{"complete":True}],["fp"],
                                               user=user,trial_keys=["new-"+str(index)])
                return 200
            except HTTPException as error:
                return error.status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(calculate,range(2)))
        self.assertEqual(sorted(outcomes),[200,403])
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT count(*) FROM league_simulation_trial_uses WHERE user_id=501")).scalar(),3)

"""Separate frontend, shared auth and nonpersistent scoring/import previews."""
import io,json,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from openpyxl import Workbook
from app.web.main import app
from app.services.auth_service import AuthService
from app.services.t90_leagues_preview_service import PreviewMatch,calculate_preview
from managed_league_test_support import ManagedLeagueDatabaseCase,export_bytes
from app.services.managed_league_common import run

def preview_team(base,sv=False):
    roles=["P"]*3+["D"]*8+["C"]*8+["A"]*6
    players=[{"player_id":base+i,"name":"Demo "+str(i),"role":role,
              "vt90":None if sv and i==19 else 6,"minutes":0 if sv and i==19 else 90,"inputs":{}}
             for i,role in enumerate(roles)]
    starters=[base+i for i in [0,3,4,5,11,12,13,14,19,20,21]]
    return {"players":players,"lineup":{"formation":"3-4-3","starters":starters,
        "bench":[p["player_id"] for p in players if p["player_id"] not in starters]}}

def preview():
    return {"home":preview_team(1,True),"away":preview_team(101)}

class PreviewUnitTests(unittest.TestCase):
    def test_scoring_reuses_substitutions_without_database_access(self):
        with patch("app.services.managed_league_common.engine.begin",side_effect=AssertionError("No database writes")):
            result=calculate_preview(PreviewMatch(**preview()))
        self.assertTrue(result["demo"]);self.assertFalse(result["official"]);self.assertFalse(result["persisted"])
        self.assertEqual(result["results"]["home"]["points"],66)
        self.assertEqual(len(result["results"]["home"]["substitutions"]),1)

    def test_malformed_and_nonfinite_payloads_are_rejected(self):
        from pydantic import ValidationError
        for change in ("duplicate","nan","too_many","negative_counter","boolean_counter"):
            data=preview()
            if change=="duplicate":data["home"]["players"][0]["player_id"]=data["home"]["players"][1]["player_id"]
            if change=="nan":data["home"]["players"][0]["vt90"]=float("nan")
            if change=="too_many":data["home"]["players"].append(data["home"]["players"][0])
            if change=="negative_counter":data["home"]["players"][0]["inputs"]={"gol_totali":-1}
            if change=="boolean_counter":data["home"]["players"][0]["inputs"]={"gol_totali":True}
            with self.subTest(change=change),self.assertRaises(ValidationError):PreviewMatch(**data)

    def test_old_dashboard_only_gains_link(self):
        import subprocess
        before=subprocess.check_output(["git","show","HEAD:app/web/static/index.html"],text=True)
        after=Path("app/web/static/index.html").read_text()
        link='      <a href="/T90Leagues" target="_blank" rel="noopener" style="display:block;padding:12px 14px;color:inherit;text-decoration:none" aria-label="Apri T90 Leagues in una nuova scheda">T90 Leagues ↗</a>\n'
        # This assertion is only needed while checking the initial implementation.
        if link not in before:self.assertEqual(after.replace(link,""),before)
        self.assertIn('data-view="managed-leagues">Le mie leghe',after)

    def test_frontend_does_not_load_dashboard_bootstrap(self):
        html=Path("T90Leagues/index.html").read_text()
        self.assertNotIn('/static/app.js',html)
        for script in ("managed_leagues.js","managed_league_lineups.js","managed_league_calendar.js","managed_league_scorecards.js","league_listone.js"):
            self.assertIn("/static/"+script,html)

class GameBoundaryTests(ManagedLeagueDatabaseCase):
    def test_public_page_static_files_and_original_app(self):
        client=self.client
        for path in ("/T90Leagues","/T90Leagues/","/app"):
            response=client.get(path)
            self.assertEqual(response.status_code,200)
        for name in ("bridge.js","game.js","game.css","i18n.js","demo.js"):
            self.assertEqual(client.get("/T90Leagues/assets/"+name).status_code,200)
        self.assertEqual(client.get("/T90Leagues/assets/../README.md").status_code,404)

    def test_same_user_sees_same_leagues_and_preview_never_changes_them(self):
        self.league();self.assign();self.calendar()
        before=self.client.get("/api/leagues").json()
        with self.engine.connect() as c:
            snapshot={table:run(c,"SELECT count(*) FROM "+table).scalar() for table in
                ("leagues","league_teams","league_rosters","league_results","vt90_publications","league_result_history")}
        response=self.client.post("/api/leagues/preview/calculate",json=preview())
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["results"]["home"]["points"],66)
        self.assertEqual(self.client.get("/api/leagues").json(),before)
        with self.engine.connect() as c:
            for table,count in snapshot.items():self.assertEqual(run(c,"SELECT count(*) FROM "+table).scalar(),count)
        read=self.client.get("/api/leagues/"+self.lid+"/seasons/"+self.sid)
        self.assertEqual(read.status_code,200)
        self.assertEqual(read.json()["league"]["id"],self.lid)

    def test_guest_basic_premium_admin_suspended_and_origin(self):
        self.league()
        for uid,expected in [(None,401),(501,200),(503,200),(502,200),(504,403)]:
            self.client.cookies.clear()
            if uid:self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
            response=self.client.post("/api/leagues/preview/calculate",json=preview())
            self.assertEqual(response.status_code,expected,(uid,response.text))
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(501))
        self.assertEqual(self.client.post("/api/leagues/preview/calculate",json=preview(),headers={"origin":"https://unrelated.invalid"}).status_code,403)

    def test_roster_file_preview_reads_without_committing(self):
        content=export_bytes(self.candidates)
        response=self.client.post("/api/leagues/preview/roster-file?filename=demo.xlsx",content=content,
            headers={"content-type":"application/octet-stream"})
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertTrue(data["demo"]);self.assertFalse(data["persisted"])
        self.assertEqual(len(data["teams"]),2)
        self.assertEqual(len(data["teams"][0]["players"]),25)
        with self.engine.connect() as c:self.assertEqual(run(c,"SELECT count(*) FROM leagues").scalar(),0)

if __name__=="__main__":unittest.main()

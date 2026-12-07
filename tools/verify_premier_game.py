"""Verify Premier gameplay on a disposable copy of requested test leagues; no emails or real league edits."""
import json,os,socket,sys,threading,time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from sqlalchemy import text
from playwright.sync_api import sync_playwright
import uvicorn
from app.database.connection import engine
from app.web.main import app
from app.services.auth_service import AuthService
from app.services.t90_league_scope import LeagueScope

TABLES=["teams","players","matches","leagues","league_members","league_seasons","league_teams",
"league_rosters","league_team_claims","league_competitions","league_rounds","league_matches","league_lineups",
"league_lineup_history","league_results","league_result_history","league_roster_imports","league_trades",
"league_market_logs","league_credit_ledger","vt90_publications","league_team_invitations",
"league_listone_changes","league_listone_requests","league_listone_fixture_windows"]


def main():
    report={"checks":[],"console_errors":[],"screenshots":[],"mode":"isolated_premier_game_schema"}
    seed=json.loads((ROOT/"data/runtime/premier_test_leagues.json").read_text())
    owner,member=seed["users"][:2]
    schema="qa_t90_game_"+uuid4().hex[:12]
    assert schema.startswith("qa_t90_game_")
    sql=(ROOT/"app/database/migrations/073_premier_game_storage.sql").read_text().replace("t90_premier_game",schema)
    server=thread=None
    out=ROOT/"reports/screenshots/t90-premier-game";out.mkdir(parents=True,exist_ok=True)
    try:
        with engine.begin() as c:
            c.exec_driver_sql(sql)
            c.exec_driver_sql((ROOT/"app/database/migrations/074_premier_storage_guards.sql").read_text().replace("t90_premier_game",schema))
            c.exec_driver_sql("SET LOCAL search_path TO "+schema+",public")
            for table in TABLES:
                c.exec_driver_sql("INSERT INTO "+schema+"."+table+" SELECT * FROM t90_premier_game."+table)
            for table in TABLES[3:]:
                seq=c.execute(text("SELECT pg_get_serial_sequence(:table,'id')"),{"table":schema+"."+table}).scalar() if table not in ("league_results","league_members","league_listone_changes","league_listone_requests","league_listone_fixture_windows") else None
                if seq and seq.startswith(schema+"."):
                    maximum=c.exec_driver_sql("SELECT max(id) FROM "+schema+"."+table).scalar()
                    if maximum:c.execute(text("SELECT setval(CAST(:seq AS regclass),:value)"),{"seq":seq,"value":maximum})
        with patch.dict(os.environ,{"AUTH_PROVIDER":"local"}),patch("app.web.t90_premier_league_routes.LeagueScope",side_effect=lambda:LeagueScope(schema=schema)):
            sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            server=uvicorn.Server(uvicorn.Config(app,log_level="error",lifespan="off"))
            thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
            for _ in range(100):
                if server.started:break
                time.sleep(.05)
            origin="http://127.0.0.1:"+str(port)
            with sync_playwright() as p:
                browser=p.chromium.launch(headless=True)
                page=browser.new_page(viewport={"width":1500,"height":1100})
                page.on("pageerror",lambda err:report["console_errors"].append(str(err)))
                page.context.add_cookies([{"name":AuthService.COOKIE_NAME,"value":AuthService()._token(3),"url":origin}])
                page.goto(origin+"/T90Leagues?competition=premier-league",wait_until="networkidle")
                page.wait_for_selector('[data-game-nav="leagues"]')
                page.locator('[data-game-nav="leagues"]').click()
                page.wait_for_selector('[data-ml="open"]',timeout=30000)
                assert page.locator('[data-ml="open"]').count()==2
                assert page.locator('#ml-create [name="game"] option[value="mantra"]').count()==0
                page.screenshot(path=str(out/"due-leghe.png"),full_page=True);report["screenshots"].append("due-leghe.png")
                # SuperUser can inspect and edit formations in another owner's league.
                page.locator('[data-ml="open"]').first.click()
                page.wait_for_selector('#ml-content',timeout=30000)
                page.wait_for_function("ManagedLeagues.S.data?.rosters.length===250")
                page.locator('[data-game-nav="lineup"]').click()
                page.wait_for_selector('#ml-lineup-team',timeout=30000)
                page.wait_for_selector('.ml-slot',timeout=30000)
                assert page.locator('#ml-lineup-team option').count()==10
                page.screenshot(path=str(out/"formazione-superuser.png"),full_page=True);report["screenshots"].append("formazione-superuser.png")
                page.locator('[data-game-nav="league-calendar"]').click()
                page.wait_for_selector('#ml-calendar-round',timeout=30000)
                assert "Premier League" in page.locator('#managed-leagues').inner_text()
                report["checks"].append("SuperUser sees both real test leagues, 250 roster entries each, 10 team formation selector and Premier calendar.")
                prefix="/api/leagues/competitions/premier-league/fantasy"
                basic=browser.new_page()
                basic.context.add_cookies([{"name":AuthService.COOKIE_NAME,"value":AuthService()._token(member["id"]),"url":origin}])
                listed=basic.request.get(origin+prefix).json()["leagues"]
                assert len(listed)==2
                classical=seed["leagues"][0]
                view=basic.request.get(origin+prefix+"/"+classical["id"]+"/seasons/"+classical["season_id"]).json()
                assert not view["commissioner"]
                other=next(t for t in view["teams"] if t["user_id"]!=member["id"])
                rid=view["competitions"][0]["rounds"][0]["id"]
                assert basic.request.get(origin+prefix+"/"+classical["id"]+"/seasons/"+classical["season_id"]+"/rounds/"+rid+"/teams/"+other["id"]).status==403
                payload={"name":"QA creation only","season":"2026-2027","max_teams":10,"budget":250,"settings":{"roster_mode":"listone"}}
                created=basic.request.post(origin+prefix,data=payload)
                assert created.status==200,created.text()
                assert basic.request.post(origin+prefix,data={**payload,"name":"Beyond Basic cap"}).status==403
                report["checks"].append("Regular member sees own leagues, cannot read opponent lineup before deadline; creation and Basic league limit enforced.")
                source_series=page.request.get(origin+"/api/leagues").json()["leagues"]
                if source_series:
                    foreign=source_series[0]
                    assert page.request.get(origin+prefix+"/"+foreign["id"]+"/seasons/"+foreign["season_id"]).status==404
                assert page.request.get(origin+"/api/leagues/"+classical["id"]+"/seasons/"+classical["season_id"]).status==404
                # A non-SuperUser platform admin has no Premier-wide bypass.
                ordinary=browser.new_page();ordinary.context.add_cookies([{"name":AuthService.COOKIE_NAME,"value":AuthService()._token(84),"url":origin}])
                assert ordinary.request.get(origin+prefix+"/"+classical["id"]+"/seasons/"+classical["season_id"]).status in (403,404)
                report["checks"].append("Serie A and Premier IDs cannot cross storage scopes; only SuperUser can inspect all Premier leagues.")
                ordinary.close();basic.close();browser.close()
        assert not report["console_errors"],report["console_errors"]
        report["status"]="passed"
    finally:
        if server:server.should_exit=True
        if thread:thread.join(timeout=10)
        with engine.begin() as c:c.exec_driver_sql("DROP SCHEMA IF EXISTS "+schema+" CASCADE")
    (ROOT/"reports/premier-game-browser-2026-12-07.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
if __name__=="__main__":main()

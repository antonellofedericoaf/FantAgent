"""Isolated UI QA: synthetic squads/ratings, no production league mutations."""
import os
os.environ["DERIVED_WARMUP_ENABLED"]="false"
os.environ["FANTACALCIO_AUTO_IMPORT"]="false"
import json,threading,time
from pathlib import Path
from unittest.mock import patch
import uvicorn
from playwright.sync_api import sync_playwright
from managed_league_test_support import ManagedLeagueDatabaseCase,AuthService,Lineups,one
from test_league_provisional import rating
import app.web.main as web

ManagedLeagueDatabaseCase.setUpClass();case=ManagedLeagueDatabaseCase();case.setUp()
ready=[p for p in json.loads(Path("data/runtime/player_avatars/catalogue.json").read_text())["players"] if p.get("avatar_status")=="ready"]
for candidate,portrait in zip(case.candidates[:50],ready[:50]):
    candidate["player_id"]=portrait["player_id"];candidate["player"]=portrait["name"]
case.games[0].update(home="AC Milan",away="AS Roma")
case.league();case.calendar()
for i in [0,1]:
    Lineups.save(case.lid,case.sid,case.rid,case.teams[i]["id"],case.owner,case.lineup(i))
case.due()
def preview(c,players,games):
    ids=[p["player_id"] for p in players]
    return {pid:rating(pid,calculated_at="2026-12-05T10:31:32+00:00") for i,pid in enumerate(ids) if i%3}
votes=patch("app.services.managed_league_provisional.load_votes",side_effect=preview);votes.start()
def identity(self,request):return AuthService().user_from_token(AuthService()._token(501))
auth=patch.object(AuthService,"user_from_request",identity);auth.start()
for service in [web.import_scheduler,web.derived_warmup,web.managed_league_maintenance]:
    service.start=lambda:False;service.stop=lambda:True
server=uvicorn.Server(uvicorn.Config(web.app,host="127.0.0.1",port=8773,log_level="error",access_log=False))
thread=threading.Thread(target=server.run,daemon=True);thread.start()
for _ in range(100):
    if server.started:break
    time.sleep(.1)
assert server.started
base="http://127.0.0.1:8773";errors=[];report={}
try:
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        context=browser.new_context(viewport={"width":1440,"height":1100},extra_http_headers={"Authorization":"Bearer qa-only"})
        def intercept(route):
            url=route.request.url
            if "/static/auth_provider.js" in url:return route.fulfill(content_type="application/javascript",body="window.fantagentAuthReady=Promise.resolve();")
            if not url.startswith(base):return route.abort()
            return route.continue_()
        context.route("**/*",intercept)
        page=context.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(base+"/app",wait_until="domcontentloaded")
        page.wait_for_function("window.FantagentAccess && state.user && state.teams.length===20",timeout=60000)
        page.evaluate("showView('managed-leagues')")
        page.locator('[data-ml="open"]').first.click()
        page.locator('[data-ml="tab"][data-id="calendar"]').click()
        page.locator('[data-ml="results"]').first.click()
        page.locator('.ml-partial').first.wait_for()
        assert page.locator('.ml-partial').count()==2
        assert page.locator(".ml-team-heading .ml-team-points").count()==2
        assert all("Parziale" in x for x in page.locator(".ml-team-points").all_text_contents())
        assert page.locator('.ml-provisional-vote').count()>0
        assert "ricalcoli" in page.locator('.ml-partial').first.inner_text()
        assert page.locator('.ml-match .ml-pitch').count()==2
        assert page.locator(".ml-pitch time[datetime]").count()>0
        assert page.locator('[data-ml="calculate"]').count()==0
        assert page.locator('[data-ml="vote"]').count()==0
        page.screenshot(path="reports/league-provisional-pitch-1440-2026-12-05.png",full_page=True)
        page.locator('[data-score-mode="list"]').click()
        assert page.locator('.ml-score-list tbody[aria-label="Panchina"]').count()==2
        assert page.locator('.ml-score-list .ml-provisional-vote').count()>0
        assert page.locator(".ml-score-list time[datetime]").count()>0
        page.screenshot(path="reports/league-provisional-list-2026-12-05.png",full_page=True)
        page.locator('#ml-score-refresh').click()
        page.locator('.ml-partial').first.wait_for()
        assert page.locator('[data-score-mode="list"]').get_attribute("aria-pressed")=="true"
        page.locator('[data-score-mode="pitch"]').click()
        page.set_viewport_size({"width":390,"height":844})
        page.screenshot(path="reports/league-provisional-pitch-390-2026-12-05.png",full_page=True)
        assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
        page.set_viewport_size({"width":1440,"height":1100})
        case.publish_fake()
        page.locator('[data-ml="tab"][data-id="calendar"]').first.click()
        page.evaluate("ManagedLeagues.reload()")
        page.locator('[data-ml="calculate"]').wait_for()
        page.locator('[data-ml="calculate"]').click()
        page.wait_for_function("document.querySelector('#ml-status').textContent.includes('Giornata calcolata')")
        page.locator('[data-ml="results"]').first.click()
        page.locator('.ml-team-points').first.wait_for()
        assert all("Finale" in x for x in page.locator(".ml-team-points").all_text_contents())
        assert page.locator(".ml-partial").count()==0
        page.screenshot(path="reports/league-final-score-top-2026-12-05.png",full_page=True)
        assert not errors,errors
        with case.engine.connect() as c:
            assert one(c,"SELECT count(*) AS n FROM league_results")["n"]==2
        report={"status":"passed","synthetic_data":True,"production_leagues_modified":False,
            "both_views":True,"future_kickoff_shown_in_both_views":True,"partial_per_team":True,"provisional_badges":True,"refresh":True,
            "official_calculation_only_on_explicit_action":True,"provisional_and_final_scores_beside_team_names":True,"mobile_overflow":False,"errors":errors}
        context.close();browser.close()
finally:
    server.should_exit=True;thread.join(timeout=8);auth.stop();votes.stop()
    case.doCleanups();ManagedLeagueDatabaseCase.cleanup()
    Path("reports/league-provisional-browser-2026-12-05.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report))

"""Manual pitch/bench placement, avatars, Tuesday gate and both match report views."""
import os
os.environ["DERIVED_WARMUP_ENABLED"]="false"
os.environ["FANTACALCIO_AUTO_IMPORT"]="false"
import json,threading,time
from pathlib import Path
from unittest.mock import patch
import uvicorn
from playwright.sync_api import sync_playwright
from managed_league_test_support import ManagedLeagueDatabaseCase,AuthService,one,run
import app.web.main as web
ManagedLeagueDatabaseCase.setUpClass();case=ManagedLeagueDatabaseCase();case.setUp()
# Use already installed portraits in these synthetic test squads.
ready=[p for p in json.loads(Path("data/runtime/player_avatars/catalogue.json").read_text())["players"] if p.get("avatar_status")=="ready"]
for candidate,portrait in zip(case.candidates[:50],ready[:50]):
    candidate["player_id"]=portrait["player_id"];candidate["player"]=portrait["name"]
case.league();case.calendar()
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
        page.locator('[data-ml="tab"][data-id="lineup"]').click()
        page.locator('#ml-lineup-editor .ml-pitch').wait_for()
        assert page.locator('[data-lineup="captain"],[data-lineup="vice"],[data-lineup="up"],[data-lineup="down"]').count()==0
        assert page.locator('.ml-bench-slots [data-lineup-slot="bench"]').count()==14
        assert page.locator('.ml-bench-slots [data-drag-player]').count()==0
        assert page.locator('.ml-roster-pool img[src*="/player_avatars/"]').count()==25
        assert page.locator('.ml-roster-pool img[src*="/cartoon-v2/"]').count()>0
        first=case.lineup(0)
        def slot(kind,index):return page.locator('[data-lineup-slot="'+kind+'"][data-index="'+str(index)+'"]')
        def choose(kind,index,pid):
            slot(kind,index).click()
            page.locator('#ml-lineup-picker[open]').wait_for()
            page.locator('[data-picker-player="'+str(pid)+'"]').click()
        slot("starters",0).click()
        assert page.locator("#ml-lineup-picker [data-picker-player]").count()==3
        page.locator('[data-picker-player="'+str(first.starters[0])+'"]').click()
        # A defender dragged onto the goalkeeper slot is rejected.
        page.locator('[data-lineup-select="'+str(first.starters[1])+'"]').drag_to(slot("starters",0))
        assert slot("starters",0).get_attribute("data-drag-player")==str(first.starters[0])
        page.locator('[data-lineup-select="'+str(first.starters[1])+'"]').drag_to(slot("starters",1))
        assert slot("starters",1).get_attribute("data-drag-player")==str(first.starters[1])
        # Used players are disabled in the roster and absent from another slot's picker.
        assigned=first.starters[1]
        assert page.locator('[data-lineup-select="'+str(assigned)+'"]').is_disabled()
        assert page.locator('[data-lineup-select="'+str(assigned)+'"]').get_attribute("draggable")=="false"
        slot("starters",2).click()
        assert page.locator('#ml-lineup-picker [data-picker-player="'+str(assigned)+'"]').count()==0
        assert page.locator("#ml-lineup-picker [data-picker-player]").count()==7
        page.locator("[data-picker-close]").click()
        for index,pid in enumerate(first.starters[2:],2):choose("starters",index,pid)
        assert page.locator('.ml-bench-slots [data-drag-player]').count()==0
        for index,pid in enumerate(first.bench):choose("bench",index,pid)
        # Reordering uses direct drag, with no arrow controls.
        bench_before=[int(slot("bench",i).get_attribute("data-drag-player")) for i in range(14)]
        slot("bench",0).drag_to(slot("bench",1))
        assert int(slot("bench",0).get_attribute("data-drag-player"))==bench_before[1]
        assert int(slot("bench",1).get_attribute("data-drag-player"))==bench_before[0]
        # A full squad has no available picker entries. Freeing a place enables that player again.
        slot("starters",1).click()
        assert page.locator("#ml-lineup-picker [data-picker-player]").count()==0
        page.locator("[data-picker-remove]").click()
        assert page.locator('[data-lineup-select="'+str(assigned)+'"]').is_enabled()
        choose("starters",1,assigned)
        page.screenshot(path="reports/league-editor-avatars-1440-2026-12-05.png",full_page=True)
        page.set_viewport_size({"width":390,"height":844})
        page.screenshot(path="reports/league-editor-avatars-390-2026-12-05.png",full_page=True)
        assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
        expected_bench=[int(slot("bench",i).get_attribute("data-drag-player")) for i in range(14)]
        page.locator('[data-lineup="save"]').click()
        page.wait_for_function("document.querySelector('#ml-status').textContent.includes('Team 0 salvata')")
        assert page.locator('[data-lineup-select]:not(:disabled)').count()==0
        with case.engine.connect() as c:
            saved=one(c,"SELECT bench FROM league_lineups WHERE team_id=:t",t=case.teams[0]["id"])
        assert saved["bench"]==expected_bench
        page.locator("#ml-lineup-team").select_option(case.teams[1]["id"])
        page.wait_for_function("document.querySelector('#ml-lineup-editor h3')?.textContent.includes('Team 1')")
        page.locator('[data-lineup="recommend"]').click()
        page.wait_for_function("document.querySelector('#ml-lineup-editor').textContent.includes('11/11 titolari')")
        assert page.locator('.ml-bench-slots [data-drag-player]').count()==0
        starters={int(v) for v in page.locator('.ml-pitch [data-drag-player]').evaluate_all("(nodes)=>nodes.map(n=>n.dataset.dragPlayer)")}
        allids=[p["player_id"] for p in case.candidates[25:50]]
        for index,pid in enumerate([i for i in allids if i not in starters]):choose("bench",index,pid)
        page.locator('[data-lineup="save"]').click()
        page.wait_for_function("document.querySelector('#ml-status').textContent.includes('Team 1 salvata')")
        page.locator('[data-ml="tab"][data-id="calendar"]').click()
        assert page.locator(".ml-calendar-table tbody tr").count()==1
        assert page.locator('[data-ml="calculate"]').count()==0
        page.set_viewport_size({"width":1440,"height":1100})
        page.screenshot(path="reports/league-calendar-table-2026-12-05.png",full_page=True)
        # The existing helper supplies a full Tuesday refresh and official publications,
        # only in this isolated schema. It does not import network data.
        case.due();case.publish_fake()
        page.evaluate("ManagedLeagues.reload()")
        page.locator('[data-ml="calculate"]').wait_for()
        page.locator('[data-ml="calculate"]').click()
        page.wait_for_function("document.querySelector('#ml-status').textContent.includes('Giornata calcolata')")
        page.locator('[data-ml="results"]').first.click()
        page.locator('[data-score-mode="pitch"]').wait_for()
        assert page.locator('.ml-match .ml-pitch').count()==2
        assert page.locator('.ml-score-bench .ml-bench-role').count()==28
        assert all(r in {"P","D","C","A"} for r in page.locator('.ml-score-bench .ml-bench-role').all_text_contents())
        page.screenshot(path="reports/league-scorecard-pitch-1440-2026-12-05.png",full_page=True)
        page.locator('[data-score-mode="list"]').click()
        assert page.locator(".ml-score-list .ml-score-player-row").count()==50
        assert page.locator('.ml-score-list tbody[aria-label="Panchina"]').count()==2
        assert page.locator('.ml-score-list tbody[aria-label="Panchina"] .ml-score-player-row').count()==28
        page.screenshot(path="reports/league-scorecard-list-2026-12-05.png",full_page=True)
        page.locator('[data-score-mode="pitch"]').click()
        page.set_viewport_size({"width":390,"height":844})
        page.screenshot(path="reports/league-scorecard-pitch-390-2026-12-05.png",full_page=True)
        assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
        assert not errors,errors
        report={"status":"passed","click_slot_filters_role":True,"valid_drag_accepted":True,"wrong_role_drag_rejected":True,
            "used_players_not_in_picker":True,"used_roster_players_disabled":True,"free_slot_reenables_player":True,
            "used_players_stay_disabled_after_save":True,"assigned_avatar_drag_still_works":True,"bench_starts_empty_14_slots":True,"bench_drag_order_saved":True,"recommendation_does_not_fill_bench":True,
            "captain_vice_badges_removed":True,"avatars_rendered":True,"calendar_table":True,"calculation_hidden_before_refresh":True,
            "calculation_enabled_after_complete_tuesday_refresh":True,"both_scorecard_views":True,"scorecard_list_bench_separated":True,"pitch_bench_roles_shown":True,"mobile_overflow":False,
            "errors":errors,"production_lineups_modified":False}
        context.close();browser.close()
finally:
    server.should_exit=True;thread.join(timeout=8);auth.stop()
    case.doCleanups();ManagedLeagueDatabaseCase.cleanup()
    Path("reports/league-editor-browser-2026-12-05.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report))

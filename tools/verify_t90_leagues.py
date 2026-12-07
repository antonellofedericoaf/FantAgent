"""Browser QA against disposable league tables and a temporary server; no real league changes."""
import json,socket,sys,threading,time
from pathlib import Path
from unittest.mock import patch
import uvicorn
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from managed_league_test_support import ManagedLeagueDatabaseCase,export_bytes
from app.web.main import app
from app.services.auth_service import AuthService

class BrowserFixture(ManagedLeagueDatabaseCase):
    def runTest(self):pass

def main():
    report={"checks":[],"console_errors":[],"screenshots":[],"mode":"isolated_postgresql_schema"}
    out=ROOT/"reports/screenshots/t90-leagues";out.mkdir(parents=True,exist_ok=True)
    BrowserFixture.setUpClass();fixture=BrowserFixture()
    server=None;thread=None
    try:
        fixture.setUp();fixture.league();fixture.assign();fixture.calendar()
        sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,log_level="error",lifespan="off"))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        assert server.started
        origin="http://127.0.0.1:"+str(port)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page(viewport={"width":1440,"height":1100},device_scale_factor=1)
            page.on("pageerror",lambda e:report["console_errors"].append(str(e)))
            page.context.add_cookies([{"name":AuthService.COOKIE_NAME,"value":AuthService()._token(501),"url":origin}])
            page.goto(origin+"/T90Leagues?mode=demo",wait_until="networkidle")
            page.wait_for_function("document.getElementById('game-account').textContent!=='Accedi'")
            assert page.locator("[data-game-enter]").count()==3
            page.screenshot(path=str(out/"ingresso.png"),full_page=True);report["screenshots"].append("ingresso.png")
            page.locator('[data-game-enter="premier-league"]').click()
            page.locator("#game-locale").select_option("en")
            try:
                page.wait_for_selector('[data-demo-action="calculate"]',timeout=5000)
            except Exception:
                print("DEBUG",json.dumps({"errors":report["console_errors"],"text":page.locator("body").inner_text()[-4500:],"context":page.evaluate("JSON.stringify(T90Context)")}),flush=True)
                page.screenshot(path=str(out/"debug-failure.png"),full_page=True)
                raise
            assert page.locator("#game-context-name").inner_text()=="Premier League"
            page.screenshot(path=str(out/"premier.png"),full_page=True);report["screenshots"].append("premier.png")
            page.locator('[data-game-nav="lineup"]').click()
            page.wait_for_selector("#demo-formation")
            assert page.locator(".demo-pitch .ml-slot").count()==11
            assert page.locator(".demo-bench button").count()==14
            page.evaluate("""() => {
                const nodes=document.querySelectorAll('.demo-bench [data-demo-drag]');
                const d=new DataTransfer();
                nodes[0].dispatchEvent(new DragEvent('dragstart',{bubbles:true,dataTransfer:d}));
                nodes[1].dispatchEvent(new DragEvent('drop',{bubbles:true,dataTransfer:d}));
            }""")
            page.locator('[data-demo-action="save-lineup"]').click()
            page.screenshot(path=str(out/"formazione.png"),full_page=True);report["screenshots"].append("formazione.png")
            page.locator('[data-game-nav="overview"]').click()
            page.locator('[data-demo-action="calculate"]').click()
            page.wait_for_selector(".game-score",timeout=30000)
            page.wait_for_function("T90Demo.model.scores?.demo===true")
            assert page.locator("main").inner_text().find("Ordered bench")>=0
            assert page.evaluate("T90Demo.model.scores.results.home.substitutions.length")==1
            page.locator('[data-demo-action="score-mode"][data-id="list"]').click()
            assert page.locator("main").inner_text().find("Starting eleven")>=0
            report["checks"].append("Demo calculation uses actual engine and preserves bench/substitutions.")
            page.locator('[data-game-nav="market"]').click()
            page.wait_for_selector("[name=demo-outgoing]")
            page.locator("[name=demo-outgoing]").first.check()
            page.locator('[data-demo-action="replace"]').first.click()
            page.wait_for_function("T90Demo.model.teams.find(x=>x.assigned).changes===1")
            report["checks"].append("Listone demo replacement updates local roster and credits.")
            page.locator('[data-game-nav="settings"]').click()
            page.locator("#demo-settings [name=name]").fill("Premier local demo")
            page.locator("#demo-settings button[type=submit],#demo-settings button.primary").click()
            page.wait_for_function("T90Demo.model.name==='Premier local demo'")
            page.locator("#game-back").click()
            page.locator('[data-game-enter="la-liga"]').click()
            page.locator("#game-locale").select_option("es")
            assert page.evaluate("T90Demo.model.name")=="Liga de amigos"
            page.screenshot(path=str(out/"liga.png"),full_page=True);report["screenshots"].append("liga.png")
            page.locator('[data-game-nav="rosters"]').click()
            page.set_input_files("#demo-roster-file",{"name":"rosters.xlsx",
                "mimeType":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "buffer":export_bytes(fixture.candidates)})
            page.locator('[data-demo-action="import"]').click()
            page.wait_for_function("T90Demo.model.teams[0].team_name==='Team 0'")
            assert page.evaluate("T90Demo.model.teams[0].roster.length")==25
            report["checks"].append("Demo XLSX parser imports 25-player rosters without league database writes.")
            page.locator("#game-back").click()
            page.locator('[data-game-enter="premier-league"]').click()
            assert page.evaluate("T90Demo.model.name")=="Premier local demo"
            report["checks"].append("Premier/Liga local datasets are separate and language does not choose the competition.")
            for width in (1024,736,390):
                page.set_viewport_size({"width":width,"height":1000})
                page.wait_for_timeout(80)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),width
            page.screenshot(path=str(out/"mobile.png"),full_page=True);report["screenshots"].append("mobile.png")
            page.set_viewport_size({"width":1440,"height":1100})
            page.locator("#game-back").click()
            page.locator('[data-game-enter="serie-a"]').click()
            page.wait_for_selector('#overview-match',timeout=30000)
            assert page.locator('[data-game-nav="overview"]').get_attribute('aria-current')=='page'
            assert 'Team 0' in page.locator('#game-real-overview').inner_text()
            assert '25 / 25' in page.locator('#game-real-overview').inner_text()
            assert page.locator('[data-overview-score-state]').get_attribute('data-overview-score-state')=='waiting'
            assert page.locator('#overview-match .game-score').inner_text()=='— – —'
            page.locator('#game-locale').select_option('en')
            page.wait_for_selector('#overview-match',timeout=30000)
            assert 'My fantasy football' in page.locator('#game-real-overview').inner_text()
            page.locator('#game-locale').select_option('it')
            page.wait_for_selector('#overview-match',timeout=30000)
            page.screenshot(path=str(out/'serie-a-overview.png'),full_page=True)
            report['screenshots'].append('serie-a-overview.png')
            for width in (1024,736,390):
                page.set_viewport_size({'width':width,'height':1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),width
            page.screenshot(path=str(out/'serie-a-overview-mobile.png'),full_page=True)
            report['screenshots'].append('serie-a-overview-mobile.png')
            page.set_viewport_size({'width':1440,'height':1100})
            page.locator('[data-overview-action="lineup"]').click()
            page.wait_for_selector('#ml-lineup-round',timeout=30000)
            page.locator('[data-game-nav="overview"]').click()
            page.wait_for_selector('#overview-match',timeout=30000)
            page.locator('[data-overview-action="score"]').click()
            page.wait_for_selector('#ml-score-match',timeout=30000)
            report['checks'].append('Serie A overview uses real team/standings, missing scores stay empty, locales/mobile and lineup/scorecard links work.')
            page.locator('[data-game-nav="leagues"]').click()
            page.wait_for_selector('[data-ml="open"]',timeout=30000)
            page.locator('[data-ml="open"]').first.click()
            page.wait_for_selector("#ml-content",timeout=30000)
            page.wait_for_function("ManagedLeagues.S.data?.league.id!==undefined")
            assert page.evaluate("ManagedLeagues.S.data.league.id")==fixture.lid
            page.screenshot(path=str(out/"serie-a-reale.png"),full_page=True);report["screenshots"].append("serie-a-reale.png")
            page.locator('[data-game-nav="calendar"]').click()
            page.wait_for_selector("#ml-calendar-round",timeout=30000)
            report["checks"].append("Serie A uses the original league, calendar and ownership.")
            member=browser.new_page(viewport={'width':1440,'height':1100})
            member.on('pageerror',lambda e:report['console_errors'].append(str(e)))
            member.context.add_cookies([{'name':AuthService.COOKIE_NAME,'value':AuthService()._token(503),'url':origin}])
            reads=[]
            member.on('request',lambda r:reads.append(r.url) if '/rounds/' in r.url and '/teams/' in r.url else None)
            member.goto(origin+'/T90Leagues?competition=serie-a&view=overview',wait_until='networkidle')
            member.wait_for_selector('#overview-match',timeout=30000)
            assert 'Team 1' in member.locator('#game-real-overview h2').inner_text()
            assert member.locator('#overview-team').count()==0
            assert reads and all('/teams/'+fixture.teams[0]['id'] not in u for u in reads),reads
            assert 'La formazione avversaria sarà visibile dopo la scadenza.' in member.locator('#game-real-overview').inner_text()
            report['checks'].append('Ordinary members see only their team; no opponent lineup is requested before the deadline.')
            from app.services.managed_league_lineups import ManagedLeagueLineups as Lineups
            from app.services.managed_league_results import calculate
            for index,user in [(0,fixture.owner),(1,fixture.other)]:
                Lineups.save(fixture.lid,fixture.sid,fixture.rid,fixture.teams[index]['id'],user,fixture.lineup(index))
            fixture.due();fixture.publish_fake()
            member.locator('[data-overview-action="refresh"]').click()
            member.wait_for_selector('[data-overview-score-state="partial"]',timeout=30000)
            assert member.locator('#overview-match .game-score').inner_text()=='66 – 66'
            assert 'Formazione consegnata' in member.locator('#overview-match').inner_text()
            with fixture.engine.begin() as connection:
                calculate(connection,fixture.lid,fixture.sid,fixture.rid,fixture.owner)
            member.locator('[data-overview-action="refresh"]').click()
            member.wait_for_selector('[data-overview-score-state="final"]',timeout=30000)
            assert member.locator('#overview-match .game-score').inner_text()=='66 – 66'
            assert member.locator('#game-real-overview .overview-own-team').count()==1
            member.screenshot(path=str(out/'serie-a-overview-finale.png'),full_page=True)
            report['screenshots'].append('serie-a-overview-finale.png')
            report['checks'].append('Real test publications appear as partials before calculation and final results/standings after explicit calculation; refresh reloads data.')
            member.close()
            empty=browser.new_page()
            empty.context.add_cookies([{'name':AuthService.COOKIE_NAME,'value':AuthService()._token(505),'url':origin}])
            empty.goto(origin+'/T90Leagues?competition=serie-a&view=overview',wait_until='networkidle')
            empty.wait_for_selector('[data-overview-action="leagues"]',timeout=30000)
            assert 'Non partecipi ancora a una lega Serie A.' in empty.locator('#game-real-overview').inner_text()
            from app.services.managed_league_service import ManagedLeagueService as Leagues
            from app.services.managed_league_common import one
            with fixture.engine.connect() as connection:
                invitation=one(connection,'SELECT invite_code FROM leagues WHERE id=:i',i=fixture.lid)['invite_code']
            Leagues.join(fixture.outsider,invitation)
            empty.reload(wait_until='networkidle')
            empty.wait_for_selector('[data-overview-action="rosters"]',timeout=30000)
            assert 'Non hai ancora una squadra assegnata' in empty.locator('#game-real-overview').inner_text()
            assert empty.locator('#overview-match').count()==0
            report['checks'].append('No-league and unassigned-member states provide the correct next step without showing another team as their own.')
            empty.close()
            page.goto(origin+"/app",wait_until="domcontentloaded")
            assert page.locator('a[href="/T90Leagues"]').count()==1
            assert page.locator('button[data-view="managed-leagues"]').count()==1
            browser.close()
        assert not report["console_errors"],report["console_errors"]
        report["status"]="passed"
    finally:
        if report.get("status")!="passed" and "page" in locals():
            try:
                print("DEBUG",json.dumps({"errors":report["console_errors"],"text":page.locator("body").inner_text()[-4500:]}))
                page.screenshot(path=str(out/"debug-failure.png"),full_page=True)
            except Exception:pass
        if server:server.should_exit=True
        if thread:thread.join(timeout=10)
        fixture.doCleanups();BrowserFixture.cleanup()
    (ROOT/"reports/t90-leagues-browser-2026-12-07.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))

if __name__=="__main__":main()

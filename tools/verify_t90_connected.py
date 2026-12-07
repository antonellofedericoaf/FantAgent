"""Browser checks use copied public football data in a disposable schema, never real price overrides."""
import json,socket,sys,threading,time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from test_t90_connected import ConnectedTests
from app.database.connection import engine as real_engine
from app.services.auth_service import AuthService
from app.web.main import app

def verify_quote_sorting(page, columns):
    for key,index in columns.items():
        button=page.locator('[data-quote-sort="'+key+'"]')
        for _ in range(2):
            before=button.locator("..").get_attribute("aria-sort")
            button.click()
            expected="descending" if before=="ascending" else "ascending"
            assert button.locator("..").get_attribute("aria-sort")==expected
            assert button.locator("span").inner_text()==("↑" if expected=="ascending" else "↓")
            values=page.locator("#game-connected tbody tr").evaluate_all(
                '''(rows,index)=>rows.map(row=>{
                    const value=row.cells[index].textContent.trim();
                    return value==="—"?null:Number(value.replaceAll(".","").replace(",","."));
                })''',index)
            numbers=[v for v in values if v is not None]
            assert values==sorted(numbers,reverse=expected=="descending")+[None]*(len(values)-len(numbers)),(key,expected)
    button.focus()
    before=button.locator("..").get_attribute("aria-sort")
    button.press("Enter")
    assert button.locator("..").get_attribute("aria-sort")!=before

def main():
    report={"checks":[],"console_errors":[],"screenshots":[],"mode":"isolated_schema"}
    out=ROOT/"reports/screenshots/t90-connected";out.mkdir(parents=True,exist_ok=True)
    ConnectedTests.setUpClass();fixture=ConnectedTests()
    server=None;thread=None
    try:
        fixture.setUp()
        names=["t90_competition_responses","t90_competition_datasets","t90_competition_ratings","t90_competition_quotations"]
        with fixture.engine.begin() as c:
            c.exec_driver_sql("TRUNCATE t90_competition_quotation_changes,t90_competition_quotations,t90_competition_ratings,t90_competition_datasets,t90_competition_responses CASCADE")
            for name in names:
                c.exec_driver_sql("INSERT INTO "+name+" SELECT * FROM public."+name+" WHERE league_id=39 AND season='2026-2027'")
        from app.services.t90_quotation_service import T90QuotationService
        T90QuotationService("serie-a","2026-2027",fixture.engine).recompute()
        with fixture.engine.begin() as c:
            for name in ("t90_initial_quotations","t90_historical_responses","t90_historical_leagues"):
                c.exec_driver_sql("TRUNCATE "+name+" CASCADE")
                c.exec_driver_sql("INSERT INTO "+name+" SELECT * FROM public."+name)
        sock=socket.socket();sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(app,log_level="error",lifespan="off"))
        thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
        for _ in range(100):
            if server.started:break
            time.sleep(.05)
        origin="http://127.0.0.1:"+str(port)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page(viewport={"width":1440,"height":1050})
            page.on("pageerror",lambda e:report["console_errors"].append(str(e)))
            page.context.add_cookies([{"name":AuthService.COOKIE_NAME,"value":AuthService()._token(502),"url":origin}])
            page.goto(origin+"/T90Leagues?competition=premier-league",wait_until="networkidle")
            page.wait_for_selector(".connected-summary",timeout=30000)
            assert "625" in page.locator("#game-connected").inner_text()
            assert page.locator('[data-game-nav="admin-quotes"]').count()==1
            page.screenshot(path=str(out/"premier-reale.png"),full_page=True);report["screenshots"].append("premier-reale.png")
            page.locator('[data-game-nav="players"]').click()
            page.wait_for_selector("#connected-filters")
            assert page.locator("#game-connected tbody tr").count()==50
            page.locator('[data-connected-action="next"]').click()
            page.wait_for_function("document.querySelector('#game-connected').textContent.includes('51–100')")
            page.locator('[data-game-nav="calendar"]').click()
            page.wait_for_selector('[data-connected-action="fixture"]')
            page.locator('[data-connected-action="fixture"]').first.click()
            page.wait_for_selector('[data-connected-action="vote"]',timeout=30000)
            page.locator('[data-connected-action="vote"]').first.click()
            page.wait_for_selector(".connected-breakdown",state="attached")
            assert "non pubblicato come ufficiale" in page.locator("#game-dialog").inner_text()
            page.locator('[data-connected-close]').click()
            page.locator('[data-game-nav="quotations"]').click()
            page.wait_for_selector("#connected-filters")
            assert page.locator("#game-connected tbody tr").count()==625
            assert "Erling Haaland" in page.locator("#game-connected").inner_text()
            assert "Erling Braut Haaland" not in page.locator("#game-connected").inner_text()
            verify_quote_sorting(page,{"initial_price":3,"price":4,"generated_price":5,"minutes":6})
            page.locator('[data-connected-action="initial-info"]').first.click()
            page.wait_for_selector("#game-dialog[open]")
            assert "2025-2026" in page.locator("#game-dialog").inner_text()
            page.locator("[data-connected-close]").click()
            page.screenshot(path=str(out/"quotazioni.png"),full_page=False);report["screenshots"].append("quotazioni.png")
            page.locator('[data-game-nav="admin-quotes"]').click()
            page.wait_for_selector('[data-connected-action="edit"]')
            page.locator('[data-connected-action="edit"]').first.click()
            page.wait_for_selector("#connected-quote-edit")
            page.locator('#connected-quote-edit [name="price"]').fill("16")
            page.locator('#connected-quote-edit [name="reason"]').fill("Correzione nella sola copia di test")
            page.screenshot(path=str(out/"superuser-correzione.png"),full_page=False);report["screenshots"].append("superuser-correzione.png")
            page.locator('#connected-quote-edit button[type="submit"]').click()
            page.wait_for_selector('[data-connected-action="edit"]')
            page.wait_for_function("!document.getElementById('game-dialog').open")
            page.wait_for_selector("#connected-filters",timeout=30000)
            report["checks"].append("Real Premier players/pagination, fixtures, vote breakdown, quotations and SuperUser correction work.")
            page.locator('[data-connected-action="edit-initial"]').first.click()
            page.wait_for_selector("#connected-initial-edit")
            page.locator('#connected-initial-edit [name="price"]').fill("17")
            page.locator('#connected-initial-edit [name="reason"]').fill("Blocco nella sola copia di test")
            page.locator('#connected-initial-edit button[type="submit"]').click()
            page.wait_for_function("!document.getElementById('game-dialog').open")
            page.wait_for_selector('[title="Bloccata dall’amministratore"]')
            report["checks"].append("Initial/current quotes are separate; historical-value/health detail and SuperUser initial override lock work.")
            for width in (1024,736,390):
                page.set_viewport_size({"width":width,"height":1000})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),width
            page.screenshot(path=str(out/"quotazioni-mobile.png"),full_page=False);report["screenshots"].append("quotazioni-mobile.png")
            page.set_viewport_size({"width":1440,"height":1050})
            page.goto(origin+"/T90Leagues?competition=serie-a&view=quotations",wait_until="networkidle")
            page.wait_for_selector("#connected-filters",timeout=30000)
            assert "Listino importato" in page.locator("#game-connected").inner_text()
            assert "Scostamento" in page.locator("#game-connected").inner_text()
            assert "Donyell Malen" in page.locator("#game-connected").inner_text()
            assert page.locator("#game-connected tbody tr").first.locator("td").count()==page.locator("#game-connected thead th").count()
            malen=page.locator("#game-connected tbody tr").filter(has_text="Donyell Malen")
            assert malen.locator("td").nth(6).inner_text()=="42"
            verify_quote_sorting(page,{"initial_price":3,"price":4,"generated_price":5,"reference_price":6,"difference":7,"minutes":8})
            report["checks"].append("Quotation headers sort numerically in both directions, keep missing values last and support keyboard activation in Serie A and Premier.")
            page.locator("#connected-quote-compare").select_option("initial")
            page.wait_for_function("document.querySelector('#game-connected').textContent.includes('Iniziale importata')")
            malen=page.locator("#game-connected tbody tr").filter(has_text="Donyell Malen")
            assert malen.locator("td").nth(4).inner_text()=="34"
            verify_quote_sorting(page,{"initial_study_a":2,"initial_study_b":3,"reference_initial_price":4,"initial_study_a_difference":5,"initial_study_b_difference":6})
            page.screenshot(path=str(out/"serie-a-confronto.png"),full_page=False);report["screenshots"].append("serie-a-confronto.png")
            page.set_viewport_size({"width":390,"height":1000})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            page.evaluate("document.querySelectorAll('.game-scroll').forEach(e=>e.scrollLeft=0)")
            page.screenshot(path=str(out/"serie-a-iniziali-mobile.png"),full_page=False);report["screenshots"].append("serie-a-iniziali-mobile.png")
            page.set_viewport_size({"width":1440,"height":1050})
            report["checks"].append("Frozen 2.55 and 2.70 initial models are shown side by side with their own differences; mobile stays within the viewport.")
            report["checks"].append("Serie A prototype shows imported reference/differences using the same model; names are compact.")
            member=browser.new_page()
            member.context.add_cookies([{"name":AuthService.COOKIE_NAME,"value":AuthService()._token(501),"url":origin}])
            member.goto(origin+"/T90Leagues?competition=premier-league&view=quotations",wait_until="networkidle")
            member.wait_for_selector("#connected-filters",timeout=30000)
            assert member.locator('[data-game-nav="admin-quotes"]').count()==0
            assert member.locator('[data-connected-action="edit"]').count()==0
            report["checks"].append("Regular account sees trial prices and no editing controls.")
            member.close();browser.close()
        assert not report["console_errors"],report["console_errors"]
        report["status"]="passed"
    finally:
        if server:server.should_exit=True
        if thread:thread.join(timeout=10)
        fixture.doCleanups();ConnectedTests.cleanup()
    (ROOT/"reports/t90-connected-browser-2026-12-07.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
if __name__=="__main__":main()

"""Isolated admin-form browser check; no imports or schedules are sent to the server."""
import json,re
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
html=(root/"app/web/static/index.html").read_text()
html=re.sub(r"<script\b[^>]*>[\s\S]*?</script>","",html,flags=re.I)
html=html.replace("<head>","<head><base href='http://127.0.0.1:8000/'>",1)
out=root/"reports/screenshots";out.mkdir(parents=True,exist_ok=True)
report={"mode":"isolated_admin_form_no_mutations","errors":[],"screenshots":[]}
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":1440,"height":1100},device_scale_factor=1)
    page.on("pageerror",lambda e:report["errors"].append(str(e)))
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith("http://127.0.0.1:8000/") else route.abort())
    page.set_content(html,wait_until="networkidle")
    page.evaluate("""() => {
        document.querySelectorAll('[data-admin-only]').forEach(e=>e.removeAttribute('data-admin-only'));
        document.querySelectorAll('.view').forEach(e=>e.classList.remove('active'));
        document.querySelector('#imports').classList.add('active');
        window.state={user:{role:'admin'},season:'2026-2027'};
        window.esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
        window.accountReady=Promise.resolve({user:state.user});
        window.toast=()=>{};
        window.showView=()=>{};
        window.api=async(path,options)=>{
            if(path.endsWith('/runs')&&options?.method==='POST'){
                window.sent=JSON.parse(options.body);
                return {id:'isolated-preview',status:'queued'};
            }
            if(path.includes('/runs/'))return {stages:[],log:'Anteprima isolata'};
            return {schedules:[],runs:[],source_activity:[]};
        };
    }""")
    page.add_script_tag(path=str(root/"app/web/static/import_center.js"))
    page.wait_for_selector("[data-daily-source]",state="attached")
    for name in ("daily-diretta-history","daily-diretta-force"):
        assert not page.locator("#"+name).is_checked()
    page.locator("#daily-diretta-history").evaluate("e=>e.closest('details').open=true")
    page.locator("#daily-diretta-history").check()
    page.locator("#daily-diretta-force").check()
    page.locator("#daily-start").click()
    page.wait_for_function("window.sent?.config?.diretta_force_ratings===true")
    payload=page.evaluate("window.sent.config")
    assert payload["diretta_history_repair"] is True and payload["diretta_force_ratings"] is True
    assert "diretta" in payload["sources"]
    report["submitted_flags"]={k:payload[k] for k in ("diretta_history_repair","diretta_force_ratings")}
    for name in ("daily-diretta-history","daily-diretta-force"):page.locator("#"+name).uncheck()
    for width,label in ((1440,"desktop"),(390,"mobile")):
        page.set_viewport_size({"width":width,"height":1100 if width>500 else 844})
        page.locator(".import-daily").scroll_into_view_if_needed()
        page.wait_for_timeout(150)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        target=out/("diretta-repair-admin-"+label+".png")
        page.locator(".import-daily").screenshot(path=str(target))
        report["screenshots"].append(str(target.relative_to(root)))
    browser.close()
assert not report["errors"],report["errors"]
report["status"]="passed"
(root/"reports/diretta-repair-ui-2026-12-05.json").write_text(json.dumps(report,indent=2))
print(json.dumps(report))

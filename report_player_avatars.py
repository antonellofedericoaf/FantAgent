"""Build the local avatar gallery and a reproducible progress/prompt report."""
from collections import Counter
from datetime import datetime
from html import escape
import json
from pathlib import Path
from prepare_player_avatars import ASSETS,CATALOGUE,RUNTIME

OUTPUT=Path("output/player_avatar_previews/cartoon-v2")


def report():
    document=json.loads(CATALOGUE.read_text())
    rows=document["players"]
    generated=[p for p in rows if (ASSETS/"cartoon-v2"/(p["api_id"]+".png")).is_file()]
    summary={"profiles":len(rows),"cartoon_ready":len(generated),
             "references":dict(Counter(p.get("reference_status","missing") for p in rows)),
             "pending_with_reference":sum(p.get("reference_status")=="available"
                and not (ASSETS/"cartoon-v2"/(p["api_id"]+".png")).exists() for p in rows)}
    prompts=[]
    cards=[]
    for p in generated:
        sidecar=RUNTIME/"prompts"/"cartoon-v2"/(p["api_id"]+".json")
        spec=json.loads(sidecar.read_text()) if sidecar.exists() else {}
        prompts.append({"api_id":p["api_id"],"name":p["name"],"prompt":spec.get("prompt"),
                        "original":p.get("generated_original"),"method":"built-in image_gen",
                        "final_asset":str(ASSETS/"cartoon-v2"/(p["api_id"]+".png"))})
        name=escape(p["name"]);team=escape(p.get("team") or "")
        cards.append('<figure><img loading="lazy" src="../../../app/web/static/player_avatars/cartoon-v2/'
                     +p["api_id"]+'.png" alt="Avatar di '+name+'"><figcaption>'+name
                     +'<small>'+team+'</small></figcaption></figure>')
    OUTPUT.mkdir(parents=True,exist_ok=True)
    OUTPUT.joinpath("progress.json").write_text(json.dumps({
        "generated_at":datetime.now().astimezone().isoformat(),"style":"cartoon-v2",
        "summary":summary,"generated":prompts,
        "reference_unavailable":[{"api_id":p["api_id"],"name":p["name"],"reason":p.get("reference_status")}
            for p in rows if p.get("reference_status")!="available"]
    },ensure_ascii=False,indent=2))
    OUTPUT.joinpath("prompt-set.json").write_text(json.dumps(prompts,ensure_ascii=False,indent=2))
    html='''<!doctype html><html lang="it"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tattica 90 - Avatar cartoon</title><style>
body{background:#12243a;color:#edf3fa;font:16px system-ui;margin:0;padding:24px}
main{max-width:1100px;margin:auto}h1{font-size:36px}p,small{color:#bdccdc}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(145px,1fr));gap:16px}
figure{margin:0;border:1px solid #334b66;border-radius:16px;overflow:hidden;background:#1a304a}
img{width:100%;height:160px;object-fit:contain;display:block}figcaption{padding:12px}
small{display:block;font-size:12px;margin-top:5px}a{color:#b9f34a}
input{padding:12px;width:min(90%,400px);margin:16px 0;font:inherit;border-radius:8px}
</style><main><h1>Gli avatar di Tattica 90</h1><p>Il nuovo stile cartoon, visibile anche nelle miniature.</p>'''
    html+='<p>'+str(len(generated))+' avatar pronti. La sostituzione del catalogo prosegue; in assenza di una foto utilizzabile viene mostrata un\u2019illustrazione neutra.</p>'
    html+='<input type="search" aria-label="Cerca un calciatore" placeholder="Cerca nome o squadra"><div class="grid">'+"".join(cards)+'</div>'
    html+='<p><a href="prompt-set.json">Prompt e file generati</a></p></main><script>document.querySelector("input").addEventListener("input",e=>{const q=e.target.value.toLocaleLowerCase();document.querySelectorAll("figure").forEach(f=>f.hidden=!f.textContent.toLocaleLowerCase().includes(q))})</script></html>'
    OUTPUT.joinpath("index.html").write_text(html)
    print(json.dumps(summary,ensure_ascii=True))


if __name__=="__main__":
    report()

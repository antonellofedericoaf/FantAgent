from pathlib import Path
import json,sys
from datetime import datetime,timezone
from install_player_avatar import install
from prepare_player_avatars import CATALOGUE
from report_player_avatars import report
pending=Path('output/player_avatar_previews/cartoon-v2/pending-review')
for pid in sys.argv[1:]:
    spec=json.loads(pending.joinpath(pid+'.json').read_text())
    target=install(pid,spec['source'],style='cartoon-v2')
    entry=next(p for p in json.loads(CATALOGUE.read_text())['players'] if p['api_id']==pid)
    sidecar=Path('data/runtime/player_avatars/prompts/cartoon-v2')/(pid+'.json')
    sidecar.write_text(json.dumps({**entry,'prompt':spec['prompt'],'generated_at':datetime.now(timezone.utc).isoformat(),'visual_review':'approved: reference traits, approved cartoon style, no branding'},ensure_ascii=False,indent=2))
    print('Installed',pid,entry['name'],str(target),flush=True)
report()
catalogue=json.loads(CATALOGUE.read_text())
assets=Path('app/web/static/player_avatars/cartoon-v2')
todo=[p for p in catalogue['players'] if p.get('reference_status')=='available' and not (assets/(p['api_id']+'.png')).exists()]
todo.sort(key=lambda p:(p.get('priority',999),p.get('team') or '',p.get('name') or ''))
count=len(list(assets.glob('*.png')))
progress=json.loads(Path('data/runtime/session_progress_20261203.json').read_text())
progress['avatars'].update(ready=count,pending_with_reference=len(todo),next_ids=[p['api_id'] for p in todo[:8]],notes='4 dicembre: utente ha autorizzato prosecuzione autonoma a lotti. Controllo visivo prima di installare. Solo builtin image_gen; nessun fallback API/CLI autorizzato. Lotti attivi e bozzetti in data/runtime/player_avatars/batch_20261204_*.json e output/player_avatar_previews/cartoon-v2/pending-review.')
progress['updated_at']=datetime.now(timezone.utc).isoformat()
Path('data/runtime/session_progress_20261203.json').write_text(json.dumps(progress,ensure_ascii=False,indent=2))
print('READY',count,'PENDING',len(todo),flush=True)

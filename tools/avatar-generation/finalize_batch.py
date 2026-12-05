"""Save a manually reviewed, already installed batch and its resumable Git checkpoint."""
import argparse
import json
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs/avatar-generation"
RUNTIME = ROOT / "data/runtime/player_avatars"

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2))

def copy_changed(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() or source.read_bytes() != target.read_bytes():
        shutil.copyfile(source, target)

def finalize(manifest_path, reviewed):
    manifest_path = (ROOT / manifest_path).resolve()
    if not manifest_path.is_relative_to(RUNTIME.resolve()):
        raise ValueError("The manifest must be inside the runtime avatar directory.")
    manifest = json.loads(manifest_path.read_text())
    ids = manifest["ids"]
    if set(ids) != set(reviewed):
        raise ValueError("Every batch member must have been manually reviewed and installed.")
    results = []
    for pid in ids:
        if not str(pid).isdigit():
            raise ValueError("Invalid player identifier.")
        sidecar = ROOT / "output/player_avatar_previews/cartoon-v2/pending-review" / (pid + ".json")
        spec = json.loads(sidecar.read_text())
        asset = ROOT / "app/web/static/player_avatars/cartoon-v2" / (pid + ".png")
        with Image.open(asset) as im:
            if im.mode != "RGBA" or im.getextrema()[-1] != (0, 255):
                raise ValueError("Transparent RGBA asset required: " + pid)
        with urllib.request.urlopen("http://127.0.0.1:8000/static/player_avatars/cartoon-v2/" + pid + ".png", timeout=5) as response:
            if response.status != 200 or response.read(8) != b"\x89PNG\r\n\x1a\n":
                raise ValueError("The installed PNG is not served: " + pid)
        results.append({**spec, "status": "installed", "visual_review": "approved",
            "asset": str(asset.relative_to(ROOT)),
            "prompt_file": "data/runtime/player_avatars/prompts/cartoon-v2/" + pid + ".json",
            "http_smoke": 200})
    catalogue_path = RUNTIME / "catalogue.json"
    catalogue = json.loads(catalogue_path.read_text())
    assets = ROOT / "app/web/static/player_avatars/cartoon-v2"
    for p in catalogue["players"]:
        if p["api_id"] in ids and (p.get("avatar_status") != "ready" or not (assets / (p["api_id"] + ".png")).exists()):
            raise ValueError("Install and catalogue the reviewed asset first: " + p["api_id"])
    ready = sum(p.get("avatar_status") == "ready" for p in catalogue["players"])
    todo = [p for p in catalogue["players"] if p.get("reference_status") == "available"
            and not (assets / (p["api_id"] + ".png")).exists()]
    todo.sort(key=lambda p: (p.get("priority", 999), p.get("team") or "", p.get("name") or ""))
    now = datetime.now(timezone.utc).isoformat()
    manifest.update(status="installed", installed_count=ready, installed_ids=ids,
                    pending_ids=[], finished_at=now, results=results)
    write_json(manifest_path, manifest)
    catalogue["last_generation_batch"] = {"manifest": str(manifest_path.relative_to(ROOT)),
                                        "status": "installed", "ids": ids, "installed_count": ready}
    write_json(catalogue_path, catalogue)
    keys = ["api_id", "player_id", "name", "team", "priority", "shirt_colors", "photo_url",
            "reference", "avatar_status", "reference_status", "reference_hash", "generation_state"]
    public = {k: v for k, v in catalogue.items() if k != "players"}
    public["players"] = [{k: p[k] for k in keys if k in p} for p in catalogue["players"]]
    write_json(DOCS / "catalogue.json", public)
    for source_dir, target_dir, pattern in [(RUNTIME / "prompts/cartoon-v2", DOCS / "prompts", "*.json"),
                                          (RUNTIME, DOCS / "manifests", "batch_*.json")]:
        for source in source_dir.glob(pattern):
            copy_changed(source, target_dir / source.name)
    checkpoint_path = DOCS / "checkpoint.json"
    checkpoint = json.loads(checkpoint_path.read_text())
    checkpoint.update(updated_at=now, ready=ready, pending_with_reference=len(todo),
        next_ids=[p["api_id"] for p in todo[:8]],
        next_players=[{"id": p["api_id"], "name": p["name"], "team": p.get("team")} for p in todo[:8]],
        last_completed_batch=manifest_path.stem, generation_active=False, active_goal=True)
    checkpoint.pop("active_batch", None)
    checkpoint.pop("generation_cell", None)
    write_json(checkpoint_path, checkpoint)
    progress_path = ROOT / "data/runtime/session_progress_20261203.json"
    progress = json.loads(progress_path.read_text())
    progress["avatars"].update(ready=ready, pending_with_reference=len(todo),
        next_ids=checkpoint["next_ids"], active_batch=None, goal_active=True,
        notes="Builtin image_gen only. Last reviewed batch: " + manifest_path.name
              + ". Continue the active goal without asking for confirmation.")
    progress["avatars"].pop("generation_cell", None)
    progress.update(updated_at=now, latest_update="Avatar batch complete: " + str(ready) + " installed.")
    write_json(progress_path, progress)
    note = ("# Avatar checkpoint " + now[:10] + " — " + str(ready) + " installed\n\n"
            + "Reviewed and installed batch " + manifest_path.name + ": " + ",".join(ids)
            + ". RGBA transparency and HTTP200 PNG verified. Remaining with references: " + str(len(todo))
            + ". Active Goal continues; next IDs: " + ",".join(checkpoint["next_ids"])
            + ". Versionable checkpoint/prompts/manifests: docs/avatar-generation/. "
            + "The separately scheduled 14:45 resume timer is not restarted by this helper.\n\n")
    for filename in ["WORK_STATUS.md", "RIPRESA_LAVORI.md"]:
        path = ROOT / filename
        path.write_text(note + path.read_text())
    return {"ready": ready, "pending_with_reference": len(todo),
            "manifest": str(manifest_path.relative_to(ROOT)), "next_ids": checkpoint["next_ids"]}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--reviewed", nargs="+", required=True)
    args = parser.parse_args()
    print(json.dumps(finalize(args.manifest, args.reviewed)))

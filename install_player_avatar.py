"""Validate and install one built-in generated avatar atomically; preserve its original."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import fcntl
from PIL import Image
from prepare_player_avatars import ASSETS,RUNTIME,CATALOGUE,save

GENERATED=Path("/mnt/c/Users/antonello.federico/.codex/generated_images")


def install(api_id,source,style="illustrated-v1"):
    if style not in {"illustrated-v1","cartoon-v2"}:
        raise ValueError("Invalid illustration style")
    destination=ASSETS if style=="illustrated-v1" else ASSETS/style
    if not api_id.isascii() or not api_id.isdigit() or len(api_id)>12:
        raise ValueError("Invalid API player ID")
    source=Path(source).resolve()
    if not source.is_relative_to(GENERATED.resolve()) or source.suffix.lower()!=".png":
        raise ValueError("Use a built-in generated PNG")
    with Image.open(source) as picture:
        if picture.mode!="RGBA" or picture.width*picture.height>16_000_000:
            raise ValueError("Expected bounded RGBA artwork")
        if picture.getextrema()[-1][0]!=0:
            raise ValueError("Expected genuine transparency")
    destination.mkdir(parents=True,exist_ok=True);RUNTIME.mkdir(parents=True,exist_ok=True)
    target=destination/(api_id+".png")
    with (RUNTIME/"install.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        catalogue=json.loads(CATALOGUE.read_text())
        entry=next((p for p in catalogue["players"] if p["api_id"]==api_id),None)
        if entry is None:
            raise ValueError("ID absent from prepared catalogue")
        if target.exists():
            if sha256(target.read_bytes()).digest()!=sha256(source.read_bytes()).digest():
                raise ValueError("Existing avatar differs; preserve it for review")
        else:
            temporary=target.with_suffix(".tmp")
            shutil.copyfile(source,temporary);temporary.replace(target)
        entry["avatar_status"]="ready";entry["avatar_file"]=str(target);entry["generation_state"]="ready"
        entry["generation_method"]="built-in image_gen"
        entry["avatar_style"]=style
        entry["generated_original"]=str(source)
        save(catalogue)
        fcntl.flock(lock,fcntl.LOCK_UN)
    return target


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--api-id",required=True)
    parser.add_argument("--source",required=True)
    parser.add_argument("--style",choices=["illustrated-v1","cartoon-v2"],default="illustrated-v1")
    args=parser.parse_args()
    print(install(args.api_id,args.source,args.style))

"""Download the public dated market archive once; existing seasonal matches stay frozen."""
import argparse,csv,gzip,hashlib,json,sys,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.services.t90_market_value_service import ROOT as DEST,SOURCE_URL

BASE="https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/"
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--refresh",action="store_true",help="Replace raw archives; frozen seasonal values are preserved.")
    args=parser.parse_args()
    DEST.mkdir(exist_ok=True)
    manifest={"source":SOURCE_URL,"status":"Historical archive; publisher updates paused in June 2026","files":{}}
    for name in ("players","player_valuations"):
        path=DEST/(name+".csv.gz")
        if args.refresh or not path.exists():
            request=urllib.request.Request(BASE+path.name,headers={"User-Agent":"Tattica90-initial-price-research/1.0"})
            temporary=path.with_suffix(".download")
            try:
                with urllib.request.urlopen(request,timeout=45) as response,temporary.open("wb") as out:
                    size=0
                    while chunk:=response.read(1024*1024):
                        size+=len(chunk)
                        if size>60*1024*1024:raise ValueError("Archivio troppo grande.")
                        out.write(chunk)
                with gzip.open(temporary,"rt") as source:
                    reader=csv.DictReader(source)
                    required={"player_id","name","date_of_birth"} if name=="players" else {"player_id","date","market_value_in_eur"}
                    if not required<=set(reader.fieldnames or []):raise ValueError("Schema archivio non valido.")
                temporary.replace(path)
            finally:
                if temporary.exists():temporary.unlink()
        manifest["files"][name]={"url":BASE+path.name,"bytes":path.stat().st_size,
            "sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    (DEST/"source_manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(json.dumps(manifest))
if __name__=="__main__":main()

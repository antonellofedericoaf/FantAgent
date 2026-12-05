
"""Bounded roster exports, including horizontal Leghe exports and explicit-role CSV."""
import csv
import io
import zipfile
from collections import Counter
from pathlib import Path
from openpyxl import load_workbook
from app.services.league_file_parser import normalize

MAX_ROSTER_UPLOAD = 4*1024*1024
CLASSIC_ROLES = ["P"]*3+["D"]*8+["C"]*8+["A"]*6


def integer(value):
    if isinstance(value,bool):
        raise ValueError("Costo non valido.")
    try:
        n = float(str(value).strip().replace(",","."))
        if not n.is_integer() or not 0<=n<=1000000000:
            raise ValueError()
        return int(n)
    except (TypeError,ValueError,OverflowError):
        raise ValueError("I costi devono essere interi non negativi.") from None


def parse_rosters(data, filename, game_mode="classic"):
    if not data or len(data)>MAX_ROSTER_UPLOAD:
        raise ValueError("File vuoto o superiore a 4 MB.")
    suffix = Path(filename).suffix.lower()
    if suffix==".xlsx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries=archive.infolist()
                if len(entries)>600 or sum(i.file_size for i in entries)>20*1024*1024:
                    raise ValueError("Archivio Excel troppo grande.")
                if any("vbaproject" in i.filename.lower() or "externallinks" in i.filename.lower() for i in entries):
                    raise ValueError("Macro e collegamenti esterni non ammessi.")
            book=load_workbook(io.BytesIO(data),read_only=True,data_only=False,keep_links=False)
            try:
                preferred=[s for s in book if s.title.upper() in {"ROSE","ROSTERS"}]
                if len(preferred)!=1 and len(book.worksheets)!=1:
                    raise ValueError("Seleziona un file con un solo foglio ROSE.")
                sheet=(preferred or book.worksheets)[0]
                if sheet.max_row>2000 or sheet.max_column>192:
                    raise ValueError("Troppe righe o colonne.")
                rows=[list(r) for r in sheet.iter_rows(values_only=True)]
            finally:
                book.close()
        except (zipfile.BadZipFile,KeyError,OSError):
            raise ValueError("File XLSX non valido.") from None
    elif suffix==".csv":
        try:
            content=data.decode("utf-8-sig")
        except UnicodeDecodeError:
            content=data.decode("cp1252")
        try:
            dialect=csv.Sniffer().sniff(content[:8192],delimiters=";,\t")
        except csv.Error:
            raise ValueError("Separatore CSV non riconosciuto.") from None
        rows=list(csv.reader(io.StringIO(content),dialect))
        if len(rows)>2000 or any(len(r)>192 for r in rows):
            raise ValueError("Troppe righe o colonne.")
    else:
        raise ValueError("Carica un file XLSX o CSV.")
    rows=[r for r in rows if any(v is not None and str(v).strip() for v in r)]
    if not rows:
        raise ValueError("Non ci sono rose nel file.")
    if any(isinstance(v,str) and v.lstrip().startswith(("=","@")) for r in rows for v in r):
        raise ValueError("Le formule non sono ammesse: esporta i valori.")
    header=[normalize(str(v or "")) for v in rows[0]]
    aliases={"team":{"squadra","team"},"name":{"calciatore","nome","player"},"role":{"ruolo","role"},"price":{"costo","prezzo","price"}}
    cols={k:next((i for i,v in enumerate(header) if v in names),None) for k,names in aliases.items()}
    teams=[]
    if all(v is not None for v in cols.values()):
        grouped={}
        for row in rows[1:]:
            if len(row)<=max(cols.values()):
                raise ValueError("Riga CSV incompleta.")
            name=str(row[cols["team"]]).strip()
            team=grouped.setdefault(name,{"name":name,"players":[]})
            raw_role=str(row[cols["role"]]).upper().strip()
            mantra_roles=None
            if game_mode=="mantra" and raw_role not in {"P","D","C","A"}:
                from app.services.league_mantra_service import parse_roles,classic_role
                parsed=parse_roles(raw_role)
                if not parsed:
                    raise ValueError("Ruolo Mantra non valido.")
                mantra_roles="/".join(parsed);raw_role=classic_role(parsed)
            player={"name":str(row[cols["name"]]).strip(),"role":raw_role,"price":integer(row[cols["price"]])}
            if mantra_roles:
                player["mantra_roles"]=mantra_roles
            team["players"].append(player)
        teams=list(grouped.values())
    else:
        start=next((i for i,r in enumerate(rows[:30]) if any(normalize(str(v or ""))=="costo" for v in r)),None)
        if start is None:
            raise ValueError("Intestazioni squadra/costo non trovate.")
        header=rows[start]
        for col in range(len(header)-1):
            if normalize(str(header[col+1] or ""))!="costo" or not str(header[col] or "").strip():
                continue
            team={"name":str(header[col]).strip(),"players":[]}
            for row in rows[start+1:]:
                name=str(row[col] or "").strip() if col<len(row) else ""
                price=row[col+1] if col+1<len(row) else None
                if normalize(name)=="totale":
                    team["declared_total"]=integer(price)
                    break
                if not name and price is None:
                    continue
                slot=len(team["players"])
                team["players"].append({"name":name,"role":CLASSIC_ROLES[slot] if slot<25 else "?","price":integer(price)})
            teams.append(team)
    if not 2<=len(teams)<=64:
        raise ValueError("Servono da 2 a 64 squadre.")
    if len({normalize(t["name"]) for t in teams})!=len(teams):
        raise ValueError("Nomi squadra duplicati.")
    for ti,team in enumerate(teams):
        if not 1<=len(team["name"])<=100 or len(team["players"])!=25:
            raise ValueError("Ogni squadra deve avere un nome e 25 calciatori.")
        roles=Counter(p["role"] for p in team["players"])
        if roles["P"]!=3 or (game_mode=="classic" and roles!=Counter({"P":3,"D":8,"C":8,"A":6})):
            raise ValueError("La rosa classica richiede 3 P, 8 D, 8 C e 6 A.")
        for pi,p in enumerate(team["players"]):
            if not 1<=len(p["name"])<=120:
                raise ValueError("Nome calciatore mancante o troppo lungo.")
            p["key"]=str(ti)+":"+str(pi)
        team["computed_total"]=sum(p["price"] for p in team["players"])
        if team.get("declared_total",team["computed_total"])!=team["computed_total"]:
            raise ValueError("Totale costi non coerente per "+team["name"]+".")
    return {"teams":teams,"players":25*len(teams),"format":"rosters"}

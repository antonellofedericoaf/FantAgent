"""Audit roster names and possible duplicate identities using local data only."""
import argparse
from collections import Counter
from datetime import datetime
from html import escape, unescape
import json
import re
from pathlib import Path

from sqlalchemy import text
from app.database.connection import engine
from app.normalization.player_names import is_abbreviated, name_tokens, compatible_full_name, clean_name, NORDIC_LETTERS, BALTIC_LETTERS, BALKAN_LETTERS
from app.services.player_name_service import PlayerNameService
from app.services.roster_identity_service import RosterIdentityService
from app.services.identity_match_evidence import index_appearances, matching_appearances

NORDIC = NORDIC_LETTERS


def audit(seasons):
    membership = {}
    teams = {}
    for season in seasons:
        latest = {}
        for roster in RosterIdentityService().load(season):
            latest.setdefault(roster["team"]["id"], roster)
        teams[season] = len(latest)
        membership[season] = {pid for r in latest.values() for pid in r["members"]}
    scope = set().union(*membership.values())
    with engine.connect() as c:
        players = [dict(r) for r in c.execute(text("""SELECT p.id,p.name,p.team_id,p.position,
            p.external_source,p.external_id,t.name AS team FROM players p
            LEFT JOIN teams t ON t.id=p.team_id WHERE p.status IS DISTINCT FROM 'MERGED'""")).mappings()]
        profiles = {r["local_player_id"]:dict(r) for r in c.execute(text("""SELECT DISTINCT ON(local_player_id)
            local_player_id,external_player_id,payload FROM api_football_datasets
            WHERE kind='player_profile' AND local_player_id=ANY(:ids)
            ORDER BY local_player_id,imported_at DESC,id DESC"""),{"ids":list(scope)}).mappings()}
        names = PlayerNameService.load(c,{p["id"]:p["name"] for p in players if p["id"] in scope})
        appearances = [dict(r) for r in c.execute(text("""SELECT a.player_id,a.match_id,a.minutes,a.starter,a.source,
            m.football_season FROM appearances a JOIN matches m ON m.id=a.match_id
            WHERE a.source IN ('diretta','api_football') AND m.football_season=ANY(:seasons)"""),
            {"seasons":seasons}).mappings()]
    indexed = index_appearances(appearances)
    played = Counter((r["football_season"],r["player_id"]) for r in appearances
                     if r["source"]=="api_football" and (r["minutes"] or 0)>0)
    abbreviations, nordic, baltic, balkan, encoding, orthography_conflicts = [], [], [], [], [], []
    for p in players:
        pid = p["id"]
        if pid not in scope:
            continue
        record = profiles.get(pid,{})
        profile = record.get("payload",{})
        official = " ".join(unescape(str(profile.get(k) or "")).strip() for k in ("firstname","lastname")).strip()
        base = {"player_id":pid,"api_id":str(record.get("external_player_id") or ""),"team":p["team"],
                "original":p["name"],"display":names[pid],"seasons":[s for s,ids in membership.items() if pid in ids],
                "played_statistics":{s:played[(s,pid)] for s in seasons},"official_name":official,
                "profile_name":profile.get("name")}
        if is_abbreviated(p["name"]):
            candidates = []
            for other in players:
                if other["id"]==pid or other["team_id"]!=p["team_id"] or is_abbreviated(other["name"]):
                    continue
                if not compatible_full_name(p["name"],other["name"]):
                    continue
                compatible = not(p["position"] and other["position"] and p["position"]!=other["position"])
                proof = matching_appearances(indexed,pid,other["id"]) if compatible else []
                candidates.append({"player_id":other["id"],"name":other["name"],"source":other["external_source"],
                    "external_id":other["external_id"],"compatible_role":compatible,"matching_appearances":len(proof)})
            full_profile = official or (profile.get("name") or "")
            status = "expanded" if names[pid]!=p["name"] else (
                "needs_review" if full_profile and not is_abbreviated(full_profile)
                and len(name_tokens(full_profile))>=2 and not compatible_full_name(p["name"],full_profile)
                else "unresolved")
            abbreviations.append({**base,"status":status,"possible_other_identities":candidates})
        reference_words = {}
        for word in re.findall(r"[^\W\d_]+",clean_name(official or profile.get("name") or "")):
            reference_words.setdefault(tuple(name_tokens(word)),set()).add(word)
        conflicts=[]
        for word in re.findall(r"[^\W\d_]+",clean_name(p["name"])):
            if word.isascii():continue
            choices=reference_words.get(tuple(name_tokens(word)),set())
            if len(choices)==1 and word.casefold()!=next(iter(choices)).casefold():
                conflicts.append({"original":word,"profile":next(iter(choices))})
        if conflicts:orthography_conflicts.append({**base,"conflicts":conflicts})
        raw_values = {p["name"],names[pid],official,unescape(profile.get("name") or "")}
        repairs = [{"original":v,"corrected":clean_name(v)} for v in raw_values if clean_name(v)!=v]
        if repairs:encoding.append({**base,"repairs":repairs})
        values = {clean_name(v) for v in raw_values}
        variants = sorted(v for v in values if v and any(letter in NORDIC for letter in v))
        if variants:
            checks = [{"original":v,"comparison":" ".join(name_tokens(v))} for v in variants]
            nordic.append({**base,"variants":checks,"display_changed":names[pid]!=p["name"]})
        baltic_variants = sorted(v for v in values if v and any(letter in BALTIC_LETTERS for letter in v))
        if baltic_variants:
            checks = [{"original":v,"comparison":" ".join(name_tokens(v))} for v in baltic_variants]
            baltic.append({**base,"variants":checks,"display_changed":names[pid]!=p["name"]})
        balkan_variants = sorted(v for v in values if v and any(letter in BALKAN_LETTERS for letter in v))
        if balkan_variants:
            checks = [{"original":v,"comparison":" ".join(name_tokens(v))} for v in balkan_variants]
            balkan.append({**base,"variants":checks,"display_changed":names[pid]!=p["name"]})
    return {"generated_at":datetime.now().astimezone().isoformat(),"provider_requests":0,
        "scope":{s:{"teams":teams[s],"roster_players":len(membership[s]),
                    "abbreviated":sum(s in r["seasons"] for r in abbreviations),
                    "abbreviated_with_played_statistics":sum(s in r["seasons"] and r["played_statistics"][s]>0 for r in abbreviations)}
                 for s in seasons},
        "summary":{"abbreviations":len(abbreviations),"expanded":sum(r["status"]=="expanded" for r in abbreviations),
                   "unresolved":sum(r["status"]=="unresolved" for r in abbreviations),
                   "profiles_to_review":sum(r["status"]=="needs_review" for r in abbreviations),
                   "nordic_names":len(nordic),"nordic_display_changed":sum(r["display_changed"] for r in nordic),
                   "baltic_names":len(baltic),"baltic_display_changed":sum(r["display_changed"] for r in baltic),"encoding_cases":len(encoding),
                   "orthography_conflicts":len(orthography_conflicts),"balkan_names":len(balkan),"balkan_display_changed":sum(r["display_changed"] for r in balkan)},
        "abbreviations":sorted(abbreviations,key=lambda r:(r["team"] or "",r["original"])),
        "nordic":sorted(nordic,key=lambda r:(r["team"] or "",r["original"])),
        "baltic":sorted(baltic,key=lambda r:(r["team"] or "",r["original"])),
        "balkan":sorted(balkan,key=lambda r:(r["team"] or "",r["original"])),"encoding_issues":encoding,"orthography_conflicts":orthography_conflicts}


def html_report(report):
    sections = []
    for title,key in [("Nomi abbreviati","abbreviations"),("Caratteri nordici","nordic"),("Caratteri baltici","baltic"),("Caratteri balcanici condivisi","balkan")]:
        rows = []
        for r in report[key]:
            statuses={"expanded":"Nome completo verificato: visualizzazione corretta","unresolved":"Nome completo non verificabile: invariato","needs_review":"Dati del profilo da verificare: invariato"}
            details = statuses.get(r.get("status"),"Grafia conservata; confronto normalizzato")
            if r.get("status")=="needs_review":details += " (profilo: "+str(r.get("official_name") or r.get("profile_name"))+")"
            if key in {"nordic","baltic","balkan"}:
                details = "; ".join(v["original"]+" → "+v["comparison"] for v in r["variants"])
            suspects = "; ".join(c["name"]+" (ID "+str(c["player_id"])+", "+str(c["matching_appearances"])+" presenze coincidenti)"
                                 for c in r.get("possible_other_identities",[]))
            cells = [r["team"],r["original"],r["display"],details,suspects]
            rows.append("<tr>"+"".join("<td>"+escape(str(v or ""))+"</td>" for v in cells)+"</tr>")
        sections.append("<h2>"+title+"</h2><table><thead><tr><th>Squadra</th><th>Nome originale</th><th>Nome visualizzato</th><th>Esito</th><th>Altre identità da verificare</th></tr></thead><tbody>"+"".join(rows)+"</tbody></table>")
    if report.get("orthography_conflicts"):
        sections.append("<h2>Lettere discordanti: mantenuta la grafia esistente</h2><ul>"+"".join("<li>"+escape(r["original"])+": "+escape("; ".join(v["original"]+" / "+v["profile"] for v in r["conflicts"]))+"</li>" for r in report["orthography_conflicts"])+"</ul>")
    if report["encoding_issues"]:
        sections.append("<h2>Errori di codifica nelle fonti</h2><ul>"+"".join("<li>"+escape(r["original"])+": "+escape("; ".join(v["original"]+" → "+v["corrected"] for v in r["repairs"]))+"</li>" for r in report["encoding_issues"])+"</ul>")
    return "<!doctype html><meta charset='utf-8'><title>Audit nomi calciatori</title><style>body{font:16px system-ui;margin:32px;color:#17233a}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccd3de;text-align:left;padding:8px}th{background:#edf1f8}</style><h1>Audit nomi calciatori</h1><p>Solo archivio locale, due stagioni Serie A. Classificazione per caratteri presenti, senza dedurre nazionalità o origine dei calciatori. I gruppi possono sovrapporsi. Correzioni di visualizzazione; nessuna fusione di identità o modifica a statistiche e voti. Le somiglianze non confermate restano da verificare.</p><pre>"+escape(json.dumps(report["summary"],ensure_ascii=False,indent=2))+"</pre>"+"".join(sections)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",default="reports/player-names-audit-2026-12-01")
    args=parser.parse_args()
    result=audit(["2026-2027","2025-2026"])
    target=Path(args.output);target.parent.mkdir(parents=True,exist_ok=True)
    target.with_suffix(".json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    target.with_suffix(".html").write_text(html_report(result))
    print(json.dumps({"scope":result["scope"],"summary":result["summary"]},ensure_ascii=True))
    for label,key in [("EXPANDED","abbreviations"),("NORDIC","nordic")]:
        for row in result[key]:
            if key=="abbreviations" and row["status"]!="expanded":
                continue
            print(label,json.dumps({k:row.get(k) for k in ("team","original","display","variants")},ensure_ascii=True))

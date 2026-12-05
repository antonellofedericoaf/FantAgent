"""Orchestrate deterministic simulation from trusted stored files and local VT90."""
import hashlib
import re
from copy import deepcopy
import json
from fastapi import HTTPException
from app.normalization.season import football_season_date_range
from app.services.site_access_service import SiteAccessService
from app.services.league_file_parser import parse_league_file
from app.services.league_player_matcher import round_catalogue
from app.services.league_simulation_store import LeagueSimulationStore
from app.services.league_simulation_engine import calculate_fixture
from app.services.league_automatic_service import match_player, automatic_fixture
from app.services.vt90_service import Vt90Service


class LeagueSimulationService:
    @staticmethod
    def upload(request, content, filename):
        from pathlib import PurePath
        source_hash=hashlib.sha256(content).hexdigest()
        if PurePath(filename).suffix.lower() in {".png",".jpg",".jpeg"}:
            from app.services.league_screenshot_ocr import read_image,parse_screenshot,ocr_slot
            with ocr_slot():
                image = read_image(content)
                pending = {"format":"image_ocr","source_hash":source_hash,"fixtures":[],
                           "ocr":{"revision":0,"reviewed":False,"status":"reading"}}
                key = LeagueSimulationStore.create(request,pending)
                try:
                    document = parse_screenshot(image)
                    document["source_hash"]=source_hash
                    document["ocr"].update(revision=1,status="draft")
                    LeagueSimulationStore.replace_image(request,key,document,0)
                except (ValueError,HTTPException):
                    pending["ocr"].update(revision=1,status="failed")
                    LeagueSimulationStore.replace_image(request,key,pending,0)
                    raise
                finally:
                    image.close()
        else:
            document = parse_league_file(content,filename)
            document["source_hash"]=source_hash
            key = LeagueSimulationStore.create(request,document)
        return {"id":key,"season_hint":document["season_hint"],"round_hint":document["round_hint"],
                "game_hint":document.get("game_hint"),
                "guest":not bool(getattr(request.state,"user",None)),
                "image_review":{"fixture":document["fixtures"][0],"ocr":document["ocr"]} if document["format"]=="image_ocr" else None,
                "fixtures":[{"index":f["index"],"home":f["home"]["name"],"away":f["away"]["name"],
                             "score":f["original_score"],"home_formation":f["home"]["formation"],"away_formation":f["away"]["formation"]} for f in document["fixtures"]]}

    @staticmethod
    def season(request, season):
        football_season_date_range(season)
        if not getattr(request.state,"user",None) and season != SiteAccessService.current_season():
            raise SiteAccessService.blocked(None,"league-simulator")

    @classmethod
    def prepare(cls, request, key, options):
        cls.season(request,options.season)
        document = LeagueSimulationStore.load(request,key,options.match_index)
        fixture = document["fixtures"][options.match_index]
        candidates, ratings = round_catalogue(options.season,options.round)
        rows = []
        learned = LeagueSimulationStore.associations(request)
        for side in ["home","away"]:
            for player in fixture[side]["players"]:
                selected, suggestions, remembered = match_player({**player,"mantra_mode":options.game_mode=="mantra"},candidates,learned)
                rows.append({**player,"side":side,"selected_id":selected,"suggestions":suggestions,"remembered":remembered})
        return {"fixture":fixture,"players":rows,
                "remembered_file_corrections":LeagueSimulationStore.file_corrections(request,document,options),
                "candidates":[{"id":c["player_id"],"name":c["player"],"role":c["classic_role"].upper(),
                               "club":c.get("team_code"),"mantra_roles":c.get("mantra_roles"),"has_vt90":bool(ratings.get(c["player_id"],{}).get("vt90") is not None),
                               "has_pure_vt90":ratings.get(c["player_id"],{}).get("vt90") is not None,
                               "has_calibrated_vt90":ratings.get(c["player_id"],{}).get("vt90") is not None} for c in candidates],
                "rated":sum(r.get("vt90") is not None for r in ratings.values()),
                "model_version":Vt90Service.MODEL_VERSION}

    @staticmethod
    def restore_options(request,document,options):
        scopes=(range(len(document["fixtures"])) if options.all_matches else [options.match_index])
        memory={"assignments":{},"corrections":{},"team_corrections":{}}
        for index in scopes:
            saved=LeagueSimulationStore.file_corrections(request,document,options.model_copy(update={"match_index":index}))
            for kind in memory:
                memory[kind].update(saved.get(kind,{}))
        if not any(memory.values()):
            return options
        values=options.model_dump()
        for kind in memory:
            saved=memory[kind]
            current=(options.assignments if kind=="assignments" else
                     {k:v.model_dump(exclude_unset=True) for k,v in getattr(options,kind).items()})
            values[kind]=({**saved,**current} if kind=="assignments" else
                          {k:{**saved.get(k,{}),**current.get(k,{})} for k in saved.keys()|current.keys()})
        return type(options).model_validate(values)

    @classmethod
    def calculate(cls, request, key, options):
        cls.season(request,options.season)
        user = getattr(request.state,"user",None)
        if options.all_matches and not user:
            raise SiteAccessService.blocked(None,"league-simulator")
        document = LeagueSimulationStore.load(request,key,None if options.all_matches else options.match_index)
        options=cls.restore_options(request,document,options)
        if not options.automatic and document.get("format")=="image_ocr" and (not document["ocr"].get("reviewed")
                or document["ocr"].get("confirmed_season")!=options.season
                or document["ocr"].get("confirmed_round")!=options.round):
            raise HTTPException(409,"Verifica e conferma la lettura dello screenshot prima del confronto.")
        if document.get("game_hint")=="mantra" and options.game_mode!="mantra":
            raise HTTPException(422,"Il file contiene ruoli Mantra: seleziona il sistema Mantra.")
        candidates, ratings = round_catalogue(options.season,options.round)
        resolved_ids = {source:c["player_id"] for c in candidates
                        for source in [c["player_id"],*c.get("source_ids",[])]}
        if any(pid is not None and pid not in resolved_ids for pid in options.assignments.values()):
            raise HTTPException(422,"Uno degli abbinamenti non appartiene alla stagione selezionata.")
        keys = {p["key"] for f in document["fixtures"] for side in ["home","away"] for p in f[side]["players"]}
        if (set(options.assignments)|set(options.corrections))-keys:
            raise HTTPException(422,"Abbinamenti o correzioni non presenti nel file.")
        for patch in options.corrections.values():
            if any(value is None for name,value in patch.model_dump(exclude_unset=True).items()
                   if name in {"name","role","bench","appearance"}):
                raise HTTPException(422,"Nome, ruolo e presenza non possono essere vuoti.")
        team_keys = {str(f["index"])+"-"+side for f in document["fixtures"] for side in ["home","away"]}
        if set(options.team_corrections)-team_keys:
            raise HTTPException(422,"Squadra non presente nel file.")
        assignments = {key:resolved_ids.get(pid) if pid is not None else None
                       for key,pid in options.assignments.items()}
        fixtures = document["fixtures"] if options.all_matches else [document["fixtures"][options.match_index]]
        reports, fingerprints = [], []
        rules = options.rules.model_dump()
        rules["model_version"] = Vt90Service.MODEL_VERSION
        rules["game_mode"] = options.game_mode
        learned = LeagueSimulationStore.associations(request)
        confirmed_keys = {key for key,pid in assignments.items() if pid is not None}
        remembered_players = []
        for source_fixture in fixtures:
            fixture = deepcopy(source_fixture)
            for side in ["home","away"]:
                team_patch = options.team_corrections.get(str(fixture["index"])+"-"+side)
                if team_patch:
                    values = team_patch.model_dump(exclude_unset=True)
                    if any(values.get(k) is None for k in ["name","formation"] if k in values):
                        raise HTTPException(422,"Nome e modulo non possono essere vuoti.")
                    fixture[side].update(values)
            for side in ["home","away"]:
                for player in fixture[side]["players"]:
                    patch = options.corrections.get(player["key"])
                    matching_player = {**player,**({k:v for k,v in patch.model_dump(exclude_unset=True).items()
                        if k in {"name","role"}} if patch else {})}
                    matching_player["mantra_mode"] = options.game_mode=="mantra"
                    if player["key"] not in assignments:
                        pid, _, remembered = match_player(matching_player,candidates,learned)
                        assignments[player["key"]] = pid
                        if remembered:
                            confirmed_keys.add(player["key"])
                    if options.game_mode=="mantra":
                        from app.services.league_mantra_service import parse_roles, classic_role
                        candidate = next((c for c in candidates if c["player_id"]==assignments.get(player["key"])),{})
                        eligible = (patch.mantra_roles if patch and patch.mantra_roles is not None
                                    else player.get("mantra_roles") or candidate.get("mantra_roles"))
                        player["mantra_roles"] = "/".join(parse_roles(eligible))
                        if player["mantra_roles"]:
                            player["role"] = classic_role(player["mantra_roles"])
                        player["mantra_mode"] = True
                    if player["key"] in options.assignments and options.assignments[player["key"]] is not None:
                        remembered_players.extend([player,matching_player])
            working, doubts, inferred = (automatic_fixture(fixture,ratings,assignments,options.corrections,
                confirmed_keys,rules) if options.automatic else (fixture,[],[]))
            report = calculate_fixture(working,ratings,assignments,rules)
            candidate_names = {c["player_id"]:c["player"] for c in candidates}
            for side in ["home","away"]:
                for row in report[side]["lineup_review"]:
                    row["matched_name"] = candidate_names.get(row["player_id"]) or row["matched_name"]

            if options.automatic:
                for side in ["home","away"]:
                    starters = [p for p in working[side]["players"] if not p["bench"]]
                    counts = [sum(p["role"]==role for p in starters) for role in ["D","C","A"]]
                    valid = len(starters)==11 and sum(p["role"]=="P" for p in starters)==1
                    if options.game_mode=="mantra":
                        from app.services.league_mantra_service import FORMATIONS
                        valid = valid and working[side]["formation"] in FORMATIONS
                    else:
                        valid = valid and bool(re.fullmatch(r"[3-5]-[2-5]-[1-3]",working[side]["formation"] or ""))
                        valid = valid and counts==list(map(int,working[side]["formation"].split("-")))
                    if not valid:
                        report["issues"].append(working[side]["name"]+": verifica gli 11 titolari e il modulo nei dettagli.")
                        report["complete"] = False
                    if any(d["side"]==side for d in doubts):
                        report["complete"] = False
                    if not report["complete"]:
                        report[side]["simulated_total"] = report[side]["simulated_goals"] = None
                if not report["complete"]:
                    report["badge"] = "SIMULAZIONE DA COMPLETARE"
                vote_field = "vt90"
                report.update(doubts=doubts,automatic=True,inferred_bonus_count=len(inferred),
                    mode="standard_bonus_estimate" if inferred else "same_league_original_bonus",
                    availability_notice=(f"Giornata {options.round}, stagione {options.season}: nessun voto VT90 disponibile. "
                        "Aggiorna calendario, statistiche e voti dalle Importazioni oppure scegli una giornata precedente."
                        if not any(r.get(vote_field) is not None for r in ratings.values()) else None),
                    mode_label=("Bonus standard VT90 dove lo screenshot mostra solo il fantavoto; puoi correggerli nei dettagli."
                        if inferred else "Bonus ricavati da voto e fantavoto del file."))
            report.update(input_format=document["format"],screenshot_reviewed=document.get("ocr",{}).get("reviewed",False),season=options.season,round=options.round,league_round=document.get("round_hint"),index=fixture["index"],
                          mode_label=report.get("mode_label","Bonus della lega applicati ai calciatori utilizzati; sostituzioni calcolate sui voti VT90."))
            reports.append(report)
            fingerprints.append(cls.fingerprint(options,fixture["index"]))
        if remembered_players:
            LeagueSimulationStore.remember_associations(request,remembered_players,assignments)
        if options.all_matches:
            for fixture in fixtures:
                selected=options.model_copy(update={"match_index":fixture["index"]})
                LeagueSimulationStore.remember_file_corrections(request,key,document,selected)
        else:
            LeagueSimulationStore.remember_file_corrections(request,key,document,options)
        # One distinct uploaded fixture/round consumes one trial; corrections,
        # repeat uploads, cards and shares reuse it.
        trial_keys = [hashlib.sha256(json.dumps([
            document.get("source_hash") or key, options.season, options.round,
            fixture["index"]],sort_keys=True).encode()).hexdigest() for fixture in fixtures]
        usage = LeagueSimulationStore.remember(key,reports,fingerprints,user=user,trial_keys=trial_keys)
        return {"results":reports,"model_version":Vt90Service.MODEL_VERSION,"simulation_usage":usage}

    @staticmethod
    def fingerprint(options, index):
        values = options.model_dump(exclude={"all_matches","snapshot_token"})
        values["match_index"] = index
        return hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()

    @classmethod
    def reviewed(cls, request, key, options):
        cls.season(request,options.season)
        if options.all_matches:
            raise HTTPException(422,"Scegli una partita alla volta.")
        document = LeagueSimulationStore.load(request,key,options.match_index)
        options=cls.restore_options(request,document,options)
        snapshot = document.get("snapshots",{}).get(options.snapshot_token)
        if not snapshot or snapshot["fingerprint"] != cls.fingerprint(options,options.match_index):
            raise HTTPException(409,"Ricalcola la partita prima di scaricare o condividere il risultato.")
        return snapshot["result"]

    @classmethod
    def share(cls, request, key, options):
        result = cls.reviewed(request,key,options)
        if not result["complete"]:
            raise HTTPException(409,"Completa gli abbinamenti e verifica totali e disponibilità VT90 prima di condividere.")
        public_result = {**result,**{side:{k:v for k,v in result[side].items() if k!="lineup_review"}
                                   for side in ["home","away"]}}
        return LeagueSimulationStore.share(request,key,public_result)

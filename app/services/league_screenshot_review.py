"""Editable OCR drafts; source fields are never silently inferred from a fantasy vote."""
from decimal import Decimal
import re
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.league_simulation_engine import select_original_eleven
from app.services.league_simulation_store import LeagueSimulationStore
from app.services.league_player_matcher import round_catalogue
from app.services.league_file_parser import ROLES
from app.services.league_mantra_service import parse_roles, FORMATIONS, allocate_players


class ImagePlayer(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    name: str = Field(default="",max_length=120)
    role: Literal["P","D","C","A"] | None = None
    bench: bool = False
    appearance: Literal["played","sv","unknown"] = "unknown"
    vote: float | None = Field(default=None,ge=0,le=10)
    fantasy_vote: float | None = Field(default=None,ge=-20,le=40)
    confirmed_bonus: float | None = Field(default=None,ge=-20,le=20)


    mantra_roles: str | None = Field(default=None,max_length=60)
    mantra_slot: int | None = Field(default=None,ge=0,le=10)
    mantra_source_penalty: int | None = Field(default=None,ge=0,le=1)

    @model_validator(mode="after")
    def valid_roles(self):
        if self.mantra_roles is not None and not parse_roles(self.mantra_roles):
            raise ValueError("Ruoli Mantra non validi.")
        return self


class ImageTeam(BaseModel):
    model_config = ConfigDict(extra="forbid",allow_inf_nan=False)
    name: str = Field(default="",max_length=120)
    formation: str = Field(default="",max_length=7)
    total: float | None = Field(default=None,ge=-100,le=500)
    players: list[ImagePlayer] = Field(max_length=40)


class ImageReview(BaseModel):
    game_mode: Literal["classic","mantra"] = "classic"
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    confirmed: bool = False
    season: str | None = Field(default=None,pattern=r"^20\d{2}-20\d{2}$")
    round: int | None = Field(default=None,ge=1,le=38)
    max_substitutions: int = Field(default=3,ge=1,le=11)
    original_score: list[int] | None = Field(default=None,min_length=2,max_length=2)
    home: ImageTeam
    away: ImageTeam

    @model_validator(mode="after")
    def score_valid(self):
        if self.original_score is not None and any(not 0 <= n <= 99 for n in self.original_score):
            raise ValueError("Risultato non valido.")
        return self


def image_review_payload(document):
    if document.get("format") != "image_ocr" or not document.get("fixtures"):
        raise HTTPException(409,"Questo caricamento non contiene uno screenshot da rivedere.")
    return {"fixture":document["fixtures"][0],"ocr":document["ocr"]}


def materialize_team(team, side, confirmed, max_substitutions, game_mode="classic"):
    result = {"name":team.name.strip(),"formation":team.formation,"total":team.total,"players":[]}
    for index, raw in enumerate(team.players):
        value = raw.model_dump()
        value["name"] = value["name"].strip()
        value["key"] = f"0-{side}-{index}"
        value["club_code"] = ""
        if raw.appearance == "sv":
            value.update(vote=None,fantasy_vote=None,confirmed_bonus=None)
        elif raw.appearance == "played":
            if raw.vote is None and raw.confirmed_bonus is not None and raw.fantasy_vote is not None:
                derived = Decimal(str(raw.fantasy_vote))-Decimal(str(raw.confirmed_bonus))
                if not 0 <= derived <= 10:
                    raise HTTPException(422,raw.name+": fantavoto e bonus non producono un voto base tra 0 e 10.")
                value["vote"] = float(derived)
                value["vote_origin"] = "derived_from_confirmed_bonus"
            elif raw.vote is not None and raw.fantasy_vote is not None:
                delta = Decimal(str(raw.fantasy_vote))-Decimal(str(raw.vote))
                if raw.confirmed_bonus is not None and abs(delta-Decimal(str(raw.confirmed_bonus)))>Decimal(".01"):
                    raise HTTPException(422,raw.name+": voto base e bonus non corrispondono al fantavoto.")
                value["confirmed_bonus"] = float(delta)
                value["vote_origin"] = "user_confirmed"
        result["players"].append(value)
    if not confirmed:
        return result
    starters = [p for p in result["players"] if not p["bench"]]
    if not result["name"] or result["total"] is None:
        raise HTTPException(422,"Conferma nome e totale originale di entrambe le squadre.")
    if len(starters)!=11 or any(not p["name"] or p["role"] not in ROLES or p["appearance"]=="unknown"
                               for p in result["players"]):
        raise HTTPException(422,"Servono 11 titolari per squadra: verifica nomi, ruoli e stato Con voto/S.V. di tutte le righe.")
    if game_mode=="mantra":
        if (team.formation not in FORMATIONS or sum(parse_roles(p.get("mantra_roles"))==("POR",) for p in starters)!=1
                or allocate_players(starters,team.formation,initial=True,fixed_slots=True) is None):
            raise HTTPException(422,"Verifica modulo, ruoli e posizioni Mantra.")
    else:
        if sum(p["role"]=="P" for p in starters)!=1 or not re.fullmatch(r"[3-5]-[2-5]-[1-3]",team.formation):
            raise HTTPException(422,"Verifica portiere e modulo Classico.")
        if [sum(p["role"]==role for p in starters) for role in ["D","C","A"]] != list(map(int,team.formation.split("-"))):
            raise HTTPException(422,"Il modulo non corrisponde ai ruoli dei titolari.")
    if any(p["appearance"]=="played" and p["fantasy_vote"] is None for p in result["players"]):
        raise HTTPException(422,"Inserisci il fantavoto di ogni riga indicata Con voto.")
    selected, _, _ = select_original_eleven(result,max_substitutions,game_mode=game_mode)
    missing = [p["name"] for p in selected if p["vote"] is None]
    if missing:
        raise HTTPException(422,"Conferma il voto base o il bonus della lega per: "+", ".join(missing[:8])+".")
    return result


class ScreenshotReviewService:
    @staticmethod
    def load(request,key):
        return image_review_payload(LeagueSimulationStore.load(request,key))

    @classmethod
    def save(cls,request,key,review):
        document = LeagueSimulationStore.load(request,key)
        image_review_payload(document)
        if document["ocr"]["revision"] != review.revision:
            raise HTTPException(409,"La revisione è cambiata. Ricarica lo screenshot prima di salvare.")
        if review.confirmed:
            if review.season is None or review.round is None:
                raise HTTPException(422,"Scegli stagione e giornata Serie A prima di confermare.")
            from app.services.league_simulation_service import LeagueSimulationService
            LeagueSimulationService.season(request,review.season)
        fixture = {"index":0,"original_score":review.original_score,
                   "home":materialize_team(review.home,"home",review.confirmed,review.max_substitutions,review.game_mode),
                   "away":materialize_team(review.away,"away",review.confirmed,review.max_substitutions,review.game_mode)}
        for side in ["home","away"]:
            old_players = document["fixtures"][0][side]["players"]
            for index, player in enumerate(fixture[side]["players"]):
                if index<len(old_players) and (player["name"],player["role"])==(old_players[index]["name"],old_players[index]["role"]):
                    for field in ["ocr_notes","ocr_confidence"]:
                        if field in old_players[index]:
                            player[field] = old_players[index][field]
        updated = {**document,"fixtures":[fixture],"snapshots":{},"game_hint":review.game_mode,
                   "ocr":{**document["ocr"],"revision":review.revision+1,"reviewed":review.confirmed,"status":"confirmed" if review.confirmed else "draft",
                          "confirmed_season":review.season if review.confirmed else None,
                          "confirmed_round":review.round if review.confirmed else None}}
        LeagueSimulationStore.replace_image(request,key,updated,review.revision)
        return image_review_payload(updated)

    @staticmethod
    def hints(request,key,options):
        from app.services.league_simulation_service import LeagueSimulationService
        LeagueSimulationService.season(request,options.season)
        document = LeagueSimulationStore.load(request,key,0)
        image_review_payload(document)
        candidates, ratings = round_catalogue(options.season,options.round)
        known = {p["player_id"] for p in candidates}
        keys = {p["key"] for side in ["home","away"] for p in document["fixtures"][0][side]["players"]}
        if set(options.assignments)-keys or any(pid is not None and pid not in known for pid in options.assignments.values()):
            raise HTTPException(422,"Abbinamenti non validi.")
        result = {}
        for key, pid in options.assignments.items():
            row = ratings.get(pid) if pid is not None else None
            if row and not row.get("provisional") and row.get("fvt90") is not None and row.get("vt90") is not None:
                result[key] = {"player_id":pid,"name":row["player"],
                               "bonus":round(float(row["fvt90"])-float(row["vt90"]),2)}
        return {"proposals":result,"notice":"Proposte dai bonus standard VT90, non lette dallo screenshot. Verifica le regole della tua lega, soprattutto rigori, assist e porta inviolata."}

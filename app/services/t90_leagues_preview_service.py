"""Disposable game previews using the real scoring engine, without database writes."""
from decimal import Decimal
from fastapi import HTTPException
from pydantic import Field, StrictInt, model_validator
from typing import Literal
from app.services.managed_league_models import Contract, LeagueSettings, Lineup
from app.services.managed_league_results import score_team, goal_count, rounded
from app.services.league_modifier_service import modifiers

COUNTERS=("gol_totali","assist_totali","ammonizioni","espulsioni_totali","autogol","rigori_sbagliati","rigori_parati","gol_subiti")

class PreviewPlayer(Contract):
    player_id:int=Field(gt=0,le=1000000)
    name:str=Field(min_length=1,max_length=100)
    role:Literal["P","D","C","A"]
    mantra_roles:str=Field(default="",max_length=100)
    vt90:float|None=Field(default=6,ge=0,le=10)
    minutes:int=Field(default=90,ge=0,le=200)
    inputs:dict[Literal["gol_totali","assist_totali","ammonizioni","espulsioni_totali","autogol","rigori_sbagliati","rigori_parati","gol_subiti"],StrictInt]=Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_counters(self):
        if any(type(n) is not int or n<0 or n>30 for n in self.inputs.values()):
            raise ValueError("Contatori demo non validi.")
        return self

class PreviewTeam(Contract):
    lineup:Lineup
    players:list[PreviewPlayer]=Field(min_length=25,max_length=25)

    @model_validator(mode="after")
    def valid_roster(self):
        ids=[p.player_id for p in self.players]
        if len(set(ids))!=25 or set(ids)!=set(self.lineup.starters+self.lineup.bench):
            raise ValueError("La formazione deve usare i 25 calciatori della rosa demo.")
        return self

class PreviewMatch(Contract):
    home:PreviewTeam
    away:PreviewTeam
    settings:LeagueSettings=Field(default_factory=LeagueSettings)

def calculate_preview(payload:PreviewMatch):
    rules=payload.settings.model_dump()
    records={}
    rosters={}
    for side in ("home","away"):
        roster=[]
        for player in getattr(payload,side).players:
            inputs={k:player.inputs.get(k,0) for k in COUNTERS}
            rating={"vt90":player.vt90,"appearance":"played" if player.vt90 is not None else "sv",
                    "minutes":player.minutes,"inputs":inputs,"sv_reason":"non_sceso_in_campo" if player.minutes==0 else "meno_di_15_minuti_senza_eventi_decisivi"}
            key=str(player.player_id)
            if key in records and records[key]!=rating:
                raise HTTPException(422,"Voti demo discordanti per lo stesso calciatore.")
            records[key]=rating
            roster.append({"player_id":player.player_id,"name":player.name,"role":player.role,
                           "mantra_roles":player.mantra_roles,"player_team":"Demo"})
        rosters[side]=roster
    games=[{"publication":{"revision":0,"match_id":0,"payload":{"players":records}}}]
    results={side:score_team(getattr(payload,side).lineup.model_dump(),rosters[side],games,rules)
             for side in ("home","away")}
    changes=modifiers(results,rules,"vote")
    for side,result in results.items():
        mod=changes[side]
        if mod["issues"]:
            raise HTTPException(422,{"message":"Regole demo da verificare.","issues":mod["issues"]})
        result["modifier_details"]=mod["items"]
        result["modifier_points"]=rounded(mod["points"])
        result["points"]=rounded(Decimal(str(result["subtotal"]))+mod["points"]+
                                Decimal(str(rules["home_advantage"] if side=="home" else 0)))
        result["goals"]=goal_count(result["points"],rules)
    return {"demo":True,"official":False,"persisted":False,"results":results}

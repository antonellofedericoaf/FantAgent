"""Validated configurable modifier tables for private league simulations."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Band(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    minimum: float = Field(ge=-100, le=100)
    points: float = Field(ge=-30, le=30)


class TableModifier(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    enabled: bool = False
    target: Literal["self","opponent"] = "self"
    bands: list[Band] = Field(default_factory=list, max_length=30)
    include_goalkeeper: bool = True

    @model_validator(mode="after")
    def ordered(self):
        values = [b.minimum for b in self.bands]
        if values != sorted(set(values)):
            raise ValueError("Le soglie devono essere crescenti e non ripetute.")
        if self.enabled and not self.bands:
            raise ValueError("Indica almeno una soglia del modificatore.")
        return self


class MidfieldBand(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    minimum: float = Field(ge=0, le=100)
    winner: float = Field(ge=-30, le=30)
    loser: float = Field(ge=-30, le=30)


class MidfieldModifier(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    enabled: bool = False
    missing_vote: float = Field(default=5,ge=0,le=10)
    bands: list[MidfieldBand] = Field(default_factory=list,max_length=30)

    @model_validator(mode="after")
    def ordered(self):
        values = [b.minimum for b in self.bands]
        if values != sorted(set(values)) or self.enabled and not values:
            raise ValueError("Indica soglie centrocampo crescenti e non ripetute.")
        return self


class FormationModifier(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    enabled: bool = False
    values: dict[str,float] = Field(default_factory=dict,max_length=11)

    @model_validator(mode="after")
    def bounded(self):
        from app.services.league_substitution_service import STANDARD_FORMATIONS
        if any(key not in STANDARD_FORMATIONS or not -30<=value<=30 for key,value in self.values.items()):
            raise ValueError("Modulo o modificatore modulo non valido.")
        return self


class ModifierRules(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    defense: TableModifier = Field(default_factory=TableModifier)
    goalkeeper: TableModifier = Field(default_factory=TableModifier)
    midfield: MidfieldModifier = Field(default_factory=MidfieldModifier)
    attack: TableModifier = Field(default_factory=TableModifier)
    formation: FormationModifier = Field(default_factory=FormationModifier)
    performance: TableModifier = Field(default_factory=TableModifier)
    d_factor: TableModifier = Field(default_factory=TableModifier)
    captain: TableModifier = Field(default_factory=TableModifier)
    captain_double_bonus: bool = False
    fair_play: bool = False
    fair_play_points: float = Field(default=1,ge=-30,le=30)

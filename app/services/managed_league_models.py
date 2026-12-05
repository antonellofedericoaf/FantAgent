
"""Validated contracts for persistent fantasy leagues."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from app.services.league_rule_models import ModifierRules


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class LeagueSettings(Contract):
    vote_type: Literal["vt90"] = "vt90"
    roster_mode: Literal["exclusive","listone"] = "exclusive"
    weekly_change_limit: int = Field(default=25, ge=0, le=250)
    market_reopen_hours: int = Field(default=12, ge=12, le=168)
    game_mode: Literal["classic","mantra"] = "classic"
    goal: float = Field(default=3, ge=0, le=10)
    assist: float = Field(default=1, ge=0, le=10)
    yellow: float = Field(default=-.5, ge=-10, le=0)
    red: float = Field(default=-1, ge=-10, le=0)
    own_goal: float = Field(default=-2, ge=-10, le=0)
    penalty_saved: float = Field(default=3, ge=0, le=10)
    penalty_missed: float = Field(default=-3, ge=-10, le=0)
    goal_conceded: float = Field(default=-1, ge=-10, le=0)
    clean_sheet: float = Field(default=0, ge=0, le=10)
    clean_sheet_minutes: int = Field(default=60, ge=1, le=120)
    first_goal: float = Field(default=66, ge=30, le=100)
    goal_interval: float = Field(default=4, ge=1, le=20)
    home_advantage: float = Field(default=0, ge=0, le=5)
    max_substitutions: int = Field(default=3, ge=0, le=11)
    substitution_mode: Literal["traditional","hybrid","dynamic"] = "traditional"
    allowed_formations: list[str] = Field(default_factory=lambda:["3-4-3","3-5-2","4-3-3","4-4-2","4-5-1","5-3-2","5-4-1"], min_length=1, max_length=20)
    office_reserve_mode: Literal["off","standard","unlimited","unique","unique_extra"] = "off"
    office_goalkeeper_vote: float = Field(default=3, ge=0, le=10)
    office_outfield_vote: float = Field(default=4, ge=0, le=10)
    mantra_substitution_mode: Literal["basic","easy","master"] = "basic"
    modifiers: ModifierRules = Field(default_factory=ModifierRules)
    market_open: bool = True
    refund_pct: int = Field(default=50, ge=0, le=100)
    trade_admin_approval: bool = True
    missing_lineup: Literal["zero","previous"] = "zero"
    postponed_policy: Literal["wait","office_after_48h"] = "wait"
    postponed_vote: float = Field(default=6, ge=0, le=10)
    auto_calculate: bool = True
    win_points: int = Field(default=3, ge=0, le=10)
    draw_points: int = Field(default=1, ge=0, le=10)
    loss_points: int = Field(default=0, ge=0, le=10)

    @model_validator(mode="after")
    def compatible(self):
        from app.services.league_mantra_service import FORMATIONS
        classic = {"3-4-3","3-5-2","4-3-3","4-4-2","4-5-1","5-3-2","5-4-1"}
        if not set(self.allowed_formations) <= (classic if self.game_mode=="classic" else set(FORMATIONS)):
            raise ValueError("Modulo non disponibile per questa modalità.")
        if self.game_mode=="mantra":
            if any(getattr(self.modifiers,k).enabled for k in ("defense","goalkeeper","midfield","attack","formation")):
                raise ValueError("Modificatori classici incompatibili con Mantra.")
            if self.modifiers.d_factor.enabled and self.modifiers.performance.enabled:
                raise ValueError("D-Factor e rendimento sono alternativi.")
        elif self.modifiers.d_factor.enabled:
            raise ValueError("D-Factor disponibile in Mantra.")
        return self


class CreateLeague(Contract):
    name: str = Field(min_length=1, max_length=100)
    season: str = Field(pattern=r"^20\d{2}-20\d{2}$")
    max_teams: int = Field(default=10, ge=2, le=64)
    budget: int = Field(default=1000, ge=1, le=1000000000)
    settings: LeagueSettings = Field(default_factory=LeagueSettings)


    @model_validator(mode="after")
    def valid_league(self):
        self.name=self.name.strip()
        if not self.name or int(self.season[5:])!=int(self.season[:4])+1:
            raise ValueError("Nome lega o stagione non validi.")
        return self


class Lineup(Contract):
    formation: str = Field(min_length=5, max_length=15)
    starters: list[int] = Field(min_length=11, max_length=11)
    bench: list[int] = Field(min_length=14, max_length=14)
    captain_id: int | None = None
    vice_captain_id: int | None = None
    revision: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def unique_players(self):
        ids = self.starters + self.bench
        if len(set(ids))!=25 or any(i<=0 for i in ids):
            raise ValueError("Servono 25 calciatori distinti.")
        if self.captain_id and self.captain_id not in self.starters:
            raise ValueError("Il capitano deve essere titolare.")
        if self.vice_captain_id and self.vice_captain_id not in ids:
            raise ValueError("Vice capitano non nella rosa.")
        if self.captain_id and self.captain_id==self.vice_captain_id:
            raise ValueError("Capitano e vice devono essere distinti.")
        return self


class Trade(Contract):
    receiver_team_id: str = Field(max_length=50)
    offered_player_ids: list[int] = Field(min_length=1, max_length=22)
    requested_player_ids: list[int] = Field(min_length=1, max_length=22)
    offered_credits: int = Field(default=0, ge=0, le=1000000000)
    requested_credits: int = Field(default=0, ge=0, le=1000000000)

    @model_validator(mode="after")
    def balanced(self):
        ids = self.offered_player_ids+self.requested_player_ids
        if len(self.offered_player_ids)!=len(self.requested_player_ids) or len(set(ids))!=len(ids) or any(i<=0 for i in ids):
            raise ValueError("Scambia lo stesso numero di giocatori, senza duplicati.")
        return self

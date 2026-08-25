from dataclasses import dataclass, field


@dataclass
class PlayerCareerStat:

    season: str

    team: str

    competition: str

    rating: float | None = None

    appearances: int | None = None

    save_percentage: float | None = None

    clean_sheets: int | None = None

    goals: int | None = None

    assists: int | None = None

    yellow_cards: int | None = None

    red_cards: int | None = None


@dataclass
class PlayerMatchData:

    external_match_id: str

    date: str

    competition: str

    source_season: str

    football_season: str

    competition_type: str

    is_friendly: bool

    home_team: str

    away_team: str

    home_score: int | None

    away_score: int | None

    competition_scope: str = "club"

    rating: float | None = None

    minutes: int | None = None

    starter: bool | None = None

    played: bool = False

    on_bench: bool = False

    absence_status: str | None = None

    substituted_in_minute: int | None = None

    substituted_out_minute: int | None = None

    goals: int | None = None

    assists: int | None = None

    yellow_cards: int | None = None

    red_cards: int | None = None

    saves: int | None = None

    shots_faced: int | None = None

    source: str = "diretta"

    match_url: str | None = None

    raw_stats: dict = field(default_factory=dict)

    @property
    def season(self):
        return self.football_season


@dataclass
class PlayerInjuryData:

    start_date: str

    end_date: str | None

    injury_type: str

    source: str = "diretta"


@dataclass
class FixtureData:

    external_match_id: str

    date: str

    kickoff_at: str

    competition: str

    football_season: str

    competition_type: str

    competition_scope: str

    home_team: str

    away_team: str

    is_friendly: bool

    status: str = "scheduled"

    home_score: int | None = None

    away_score: int | None = None

    source: str = "diretta"

    match_url: str | None = None


@dataclass
class PlayerData:

    name: str

    external_source: str

    external_id: str

    position: str | None = None

    role: str | None = None

    nationality: str | None = None

    birth_date: str | None = None

    height: int | None = None

    preferred_foot: str | None = None

    market_value: float | None = None

    profile_url: str | None = None

    career_stats: list[PlayerCareerStat] = field(
        default_factory=list
    )

    matches: list[PlayerMatchData] = field(
        default_factory=list
    )

    injuries: list[PlayerInjuryData] = field(
        default_factory=list
    )

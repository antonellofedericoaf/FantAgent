from dataclasses import dataclass, field


@dataclass
class TacticalRoleData:

    name: str

    external_id: str

    primary_position: str | None

    positions: list[str] = field(default_factory=list)

    raw_positions: list[str] = field(default_factory=list)

    profile_url: str | None = None

    source: str = "fotmob"

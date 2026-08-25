from types import SimpleNamespace

from app.collectors.fotmob.parser import (
    FotmobSquadParser,
)
from app.services.tactical_role_service import (
    TacticalRoleService,
)
from app.collectors.fotmob.team_resolver import (
    FotmobTeamResolver,
)


html = """
<table>
  <tr>
    <td><a href="/players/414906/giovanni-di-lorenzo">
      <span class="css-SquadPlayerName">Giovanni Di Lorenzo</span>
      Knee injury icInjury
    </a></td>
    <td title="Right-back, Center-back">RB, CB, RWB, RM</td>
  </tr>
  <tr>
    <td><a href="/players/129745/coach">Coach Name</a></td>
    <td>Coach</td>
  </tr>
</table>
"""

players = FotmobSquadParser().parse(html)

assert len(players) == 1
assert players[0].external_id == "414906"
assert players[0].primary_position == "right_back"
assert players[0].positions == [
    "right_back",
    "centre_back",
    "right_wing_back",
    "right_midfield",
]

roster = [
    SimpleNamespace(
        name="Di Lorenzo Giovanni"
    ),
    SimpleNamespace(
        name="Obaretin Nosa"
    ),
]
source = [
    players[0],
    SimpleNamespace(
        name="Nosa Edward Obaretin"
    ),
]

matches, unmatched, source_only = (
    TacticalRoleService._match_players(
        roster,
        source,
    )
)

assert len(matches) == 2
assert unmatched == []
assert source_only == []

assert FotmobTeamResolver().resolve("Fiorentina") == (
    "https://www.fotmob.com/teams/8535/overview/fiorentina"
)

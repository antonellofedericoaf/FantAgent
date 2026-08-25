from app.services.fantacalcio_service import FantacalcioService


QUOTATIONS_HTML = """
<table><tbody><tr class="player-row">
  <th class="player-role-classic"><span class="role" data-value="a"></span></th>
  <th class="player-role-mantra"><span class="role role-mantra" data-value="pc"></span></th>
  <th><a class="player-name player-link"
    href="https://www.fantacalcio.it/serie-a/squadre/inter/martinez-l/2764">
    <span>Martinez L.</span></a></th>
  <td data-col-key="sq">INT</td><td data-col-key="c_qi">35</td>
  <td data-col-key="c_qa">36</td><td data-col-key="c_fvm">370</td>
  <td data-col-key="m_qi">35</td><td data-col-key="m_qa">36</td>
  <td data-col-key="m_fvm">380</td>
</tr></tbody></table>
"""

STATS_HTML = """
<table><tbody><tr class="player-row">
  <th class="player-role-classic"><span class="role" data-value="a"></span></th>
  <th class="player-role-mantra"><span class="role role-mantra" data-value="pc"></span></th>
  <th><a class="player-name player-link"
    href="https://www.fantacalcio.it/serie-a/squadre/inter/martinez-l/2764">
    <span>Martinez L.</span></a></th>
  <td data-col-key="sq">INT</td><td data-col-key="pg">7</td>
  <td data-col-key="mv">6,43</td><td data-col-key="mfv">8,21</td>
  <td data-col-key="gol">4</td><td data-col-key="gs">0</td>
  <td data-col-key="rig">1 / 1</td><td data-col-key="rp">0</td>
  <td data-col-key="ass">2</td><td data-col-key="amm">1</td>
  <td data-col-key="esp">0</td>
</tr></tbody></table>
"""

quotes = FantacalcioService.parse_quotations(QUOTATIONS_HTML)
assert len(quotes) == 1
assert quotes[0]["external_player_id"] == 2764
assert quotes[0]["team_slug"] == "inter"
assert quotes[0]["classic_current"] == 36
assert quotes[0]["mantra_roles"] == ["pc"]

stats = FantacalcioService.parse_statistics(STATS_HTML)
assert len(stats) == 1
assert stats[0]["average_rating"] == 6.43
assert stats[0]["fantasy_average"] == 8.21
assert stats[0]["penalties_scored"] == 1
assert stats[0]["penalties_taken"] == 1

service = FantacalcioService()
assessment = service._assessment(
    quotes[0],
    stats[0],
    {
        "appearances": 7,
        "recent_starter_rate": 1.0,
        "played_last_match": False,
        "average_rating": 6.8,
        "goals": 4,
        "assists": 2,
    },
)
assert assessment["increase_probability"] <= 35
assert assessment["reasons"]
print("[OK] parser e suggerimenti Fantacalcio.it")

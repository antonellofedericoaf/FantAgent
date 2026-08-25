from pathlib import Path

from app.collectors.diretta.fixture_parser import FixtureParser


html = Path("debug_diretta.html").read_text(
    encoding="utf-8"
)
fixtures = FixtureParser().parse(html)

assert len(fixtures) >= 3

first = fixtures[0]
assert first.external_match_id == "GztEXCLr"
assert first.home_team == "Napoli (Ita)"
assert first.away_team == "Osasuna (Esp)"
assert first.competition == "Amichevoli per Club"
assert first.competition_type == "friendly"
assert first.competition_scope == "club"
assert first.football_season == "2026-2027"

official = next(
    fixture
    for fixture in fixtures
    if fixture.external_match_id == "z9lazV4t"
)
assert official.home_team == "Genoa"
assert official.away_team == "Napoli"
assert official.competition == "Serie A"
assert official.competition_type == "official"
assert official.football_season == "2026-2027"

results_html = '''
<script>
cjs.initialFeeds["summary-results"] = {
  data: `SA÷1¬~ZA÷ITALIA¬~AA÷old123¬AD÷1780000000¬AE÷Napoli¬AF÷Inter¬~AA÷new456¬AD÷1780100000¬AE÷Roma¬AF÷Napoli¬`
};
</script>
'''
assert FixtureParser().parse_result_ids(results_html) == [
    "old123", "new456",
]

from app.collectors.diretta.match_event_parser import (
    MatchEventParser,
)
from app.models.player_data import PlayerMatchData


payload = (
    "III÷one¬IA÷1¬IB÷66'¬"
    "IE÷6¬IF÷Meret A.¬IM÷EBsz2tTd¬"
    "IE÷7¬IF÷Contini N.¬IM÷GUUR3bc3¬~"
    "III÷two¬IA÷1¬IB÷67'¬"
    "IE÷6¬IF÷Politano M.¬IM÷lxWZKRDD¬"
    "IE÷7¬IF÷Barido F.¬IM÷OWQwOJlR¬~"
)


def new_match():
    return PlayerMatchData(
        external_match_id="CvizueT8",
        date="26.07.26",
        competition="Amichevoli",
        source_season="2026-2026",
        football_season="2026-2027",
        competition_type="friendly",
        is_friendly=True,
        home_team="Napoli",
        away_team="Carrarese",
        home_score=2,
        away_score=0,
    )


parser = MatchEventParser()

meret = parser.enrich_match(
    new_match(),
    "EBsz2tTd",
    payload,
)
assert meret.starter is True
assert meret.on_bench is False
assert meret.substituted_out_minute == 66
assert meret.substituted_in_minute is None

contini = parser.enrich_match(
    new_match(),
    "GUUR3bc3",
    payload,
)
assert contini.starter is False
assert contini.on_bench is True
assert contini.substituted_in_minute == 66
assert contini.substituted_out_minute is None

unknown = parser.enrich_match(
    new_match(),
    "unknown",
    payload,
)
assert unknown.starter is None
assert unknown.on_bench is False

full_match = new_match()
full_match.played = True
full_match.minutes = 90
parser.enrich_match(full_match, "unknown", payload)
assert full_match.starter is True

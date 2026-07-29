import json
from pathlib import Path

from app.collectors.diretta.player_parser import PlayerParser


CAPTURE = Path(
    "network_captures/20260729_113338/"
    "042_load_more_matches_plm_EBsz2tTd_1.json"
)

payload = json.loads(
    CAPTURE.read_text(encoding="utf-8")
)
matches = PlayerParser().parse_last_matches_payload(
    payload
)

assert len(matches) == 25
assert payload["hasMoreLastMatches"] is True
assert payload["rowsLimitNext"] == 25
assert len({
    match.external_match_id
    for match in matches
}) == len(matches)

lecce = next(
    match
    for match in matches
    if match.external_match_id == "UgVi7k6c"
)

assert lecce.minutes == 90
assert lecce.saves == 1
assert lecce.shots_faced == 2
assert lecce.rating == 6.5

print("Partite pagina aggiuntiva:", len(matches))
print(lecce)

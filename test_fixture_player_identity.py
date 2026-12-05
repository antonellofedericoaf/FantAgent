"""Cross-provider match identity regressions: initials, marks and ambiguity."""
from copy import deepcopy
import pytest
from app.services.fixture_player_identity_service import infer_links
from app.services.team_match_service import TeamMatchService


def observations(short="J. Vásquez", full="Vasquez Johan", count=6):
    rows = []
    for day in range(1,count+1):
        for pid,source,name in ((1,"diretta",full),(2,"api_football",short)):
            rows.append({"player_id":pid,"source":source,"name":name,"team":"Genoa",
                         "date":f"{day:02d}.11.26","home_team":"Genoa","away_team":"Roma",
                         "minutes":45+day,"starter":True})
    return rows


@pytest.mark.parametrize("short,full", [
    ("J. Vásquez","Vasquez Johan"), ("R. Højlund","Hojlund Rasmus"),
    ("T. Heggem","Lysaker Heggem Torbjorn"), ("Ł. Skorupski","Skorupski Lukasz"),
    ("J. Ziółkowski","Ziolkowski Jan"), ("A. Guðmundsson","Gudmundsson Albert"),
    ("Þ. Helgason","Helgason Thorir"), ("O. Sørensen","Sorensen Oliver"),
])
def test_initial_and_diacritics_have_repeated_identity_evidence(short,full):
    assert infer_links(observations(short,full))["links"]=={1:2}


def test_homonyms_are_not_disambiguated_by_coincidental_minutes():
    rows = observations()
    rows += [{**r,"player_id":3,"name":"Julian Vasquez","minutes":3} for r in rows if r["source"]=="diretta"]
    assert infer_links(rows)["links"]=={}


def test_other_team_or_insufficient_fixtures_do_not_link():
    rows = observations(count=2)
    assert infer_links(rows)["links"]=={}
    for r in rows:
        if r["source"]=="api_football":
            r["team"]="Roma"
    assert infer_links(rows)["links"]=={}


def test_one_participation_error_does_not_destroy_ten_matching_fixtures():
    rows = observations(count=11)
    rows[-1]["minutes"]=3
    result = infer_links(rows)
    assert result["links"]=={1:2}
    assert len(result["reviewed"][0]["participation_disagreements"])==1
    assert result["reviewed"][0]["matching_fixtures"]==10


def test_repeated_participation_conflicts_block_identity():
    rows = observations()
    rows[-1]["minutes"]=3
    rows[-3]["minutes"]=3
    assert infer_links(rows)["links"]=={}


def test_duplicate_rows_do_not_inflate_evidence():
    rows = observations(count=1)
    assert infer_links(rows*10)["links"]=={}


def fixture_players():
    return {
        1:{"player_id":1,"player":"Vasquez Johan","source":"diretta","team":"Genoa",
           "minutes":90,"starter":True,"played":True,"goals":1,"assists":0,"rating":6.2,"source_player_ids":[1]},
        2:{"player_id":2,"player":"J. Vásquez","source":"api_football","team":"Genoa",
           "minutes":90,"starter":True,"played":True,"goals":1,"assists":0,"rating":7.1,"source_player_ids":[2]},
    }


def test_one_fixture_merge_preserves_api_identity_and_never_sums_goals():
    result = list(TeamMatchService._coalesce_fixture_players(fixture_players()).values())
    assert len(result)==1
    assert result[0]["player_id"]==2
    assert result[0]["player"]=="Vasquez Johan"
    assert result[0]["goals"]==1
    assert result[0]["rating"]==7.1
    assert result[0]["source"]=="api_football+diretta"


def test_one_fixture_mismatch_or_homonym_remains_separate():
    rows = fixture_players()
    rows[2]["minutes"]=70
    assert len(TeamMatchService._coalesce_fixture_players(rows))==2
    rows = fixture_players()
    rows[3]={**rows[1],"player_id":3,"player":"Julian Vasquez","minutes":3}
    assert len(TeamMatchService._coalesce_fixture_players(rows))==3


def test_lineup_row_with_same_resolved_identity_cannot_duplicate_real_appearance():
    rows = fixture_players()
    rows[1]["player"] = "Sow Djibril"
    rows[2] = {**rows[1],"player":"D. Sow","source":"lineup","minutes":None,"rating":None}
    result = list(TeamMatchService._coalesce_fixture_players(rows).values())
    assert len(result)==1
    assert result[0]["minutes"]==90 and result[0]["rating"]==6.2

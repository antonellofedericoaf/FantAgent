"""VT90 lineup changes must not rewrite the original result or mask missing data."""
from copy import deepcopy
import pytest
from app.services.league_file_parser import parse_league_file
from app.services.league_simulation_engine import calculate_fixture
from app.services.league_automatic_service import automatic_fixture
from app.services.league_vt90_lineup_service import confirmed_vt90_sv, SHORT_APPEARANCE_SV
from app.web.league_simulator_routes import Rules
from test_league_simulator import export_bytes, rating_fixture


def scenario():
    fixture = parse_league_file(export_bytes(),"test.xlsx")["fixtures"][0]
    _,ratings = rating_fixture()
    fixture["home"]["players"][-1]["role"]="D"
    ratings[23].update(classic_role="D",vt90=7)
    ratings[2].update(vt90=None,sv_reason=SHORT_APPEARANCE_SV,minutes=13,played=True)
    assignments = {p["key"]:int(p["name"].split()[-1]) for side in ("home","away") for p in fixture[side]["players"]}
    rules = {**Rules().model_dump(),"game_mode":"classic"}
    return fixture,ratings,assignments,rules


def test_sv_replaces_starter_and_preserves_original_eleven_and_total():
    fixture,ratings,assignments,rules = scenario()
    before = deepcopy(fixture)
    prepared,doubts,_ = automatic_fixture(fixture,ratings,assignments,{},set(),rules)
    report = calculate_fixture(prepared,ratings,assignments,rules)
    assert not doubts and report["complete"],report["issues"]
    assert report["home"]["original_total"]==66
    assert report["home"]["simulated_total"]==72
    assert [r["player_id"] for r in report["home"]["players"]]==[1,23,*range(3,12)]
    assert [r["player_id"] for r in report["home"]["original_players"]]==list(range(1,12))
    assert report["home"]["substitutions"][0]["reason"]=="vt90_sv"
    assert fixture==before
    row = next(r for r in report["home"]["lineup_review"] if r["player_id"]==2)
    assert row["vote"]==6 and row["original_counted"] and not row["counted"]
    assert row["appearance"]=="played" and row["vt90_sv_reason"]==SHORT_APPEARANCE_SV


@pytest.mark.parametrize("rating", [
    {"vt90":None,"played":False,"minutes":0},
    {"vt90":None,"played":False,"minutes":None,"sv_reason":"minutaggio_non_disponibile"},
    {"vt90":None,"minutes":60,"sv_reason":"sv_confermato"},
    {"vt90":None,"vt90_status":"sv","minutes":60},
])
def test_all_confirmed_sv_causes_replace_without_a_question(rating):
    fixture,ratings,assignments,rules = scenario()
    ratings[2] = {**rating,"player":"Bacco 2","classic_role":"D"}
    prepared,doubts,_ = automatic_fixture(fixture,ratings,assignments,{},set(),rules)
    report = calculate_fixture(prepared,ratings,assignments,rules)
    assert not doubts and report["complete"],report["issues"]
    assert report["home"]["players"][1]["player_id"]==23


@pytest.mark.parametrize("rating", [
    {},
    {"vt90":None,"minutes":None,"sv_reason":"minutaggio_non_disponibile"},
    {"vt90":None,"minutes":80,"sv_reason":"statistiche_non_disponibili","vt90_status":"sv"},
    {"vt90":None,"minutes":80,"sv_reason":"ruolo_non_disponibile"},
    {"vt90":None,"minutes":13,"sv_reason":SHORT_APPEARANCE_SV,"provisional":True},
])
def test_missing_identity_data_or_live_match_never_causes_a_substitution(rating):
    fixture,ratings,assignments,rules = scenario()
    ratings[2] = {**rating,"player":"Bacco 2","classic_role":"D"}
    assert not confirmed_vt90_sv(ratings[2])
    prepared,doubts,_ = automatic_fixture(fixture,ratings,assignments,{},set(),rules)
    report = calculate_fixture(prepared,ratings,assignments,rules)
    assert not report["complete"]
    assert any(d["key"]=="0-home-1" and d["missing_vt90"] for d in doubts)
    assert not report["home"]["substitutions"]


def test_sv_reserve_is_skipped_in_bench_order():
    fixture,ratings,assignments,rules = scenario()
    first = fixture["home"]["players"][-1]
    fixture["home"]["players"].append({**first,"key":"0-home-13","name":"Next 25"})
    assignments["0-home-13"]=25
    ratings[25]={**ratings[23],"player_id":25}
    ratings[23].update(vt90=None,sv_reason=SHORT_APPEARANCE_SV)
    prepared,doubts,_ = automatic_fixture(fixture,ratings,assignments,{},set(),rules)
    report = calculate_fixture(prepared,ratings,assignments,rules)
    assert not doubts and report["complete"]
    assert report["home"]["substitutions"][0]["in_key"]=="0-home-13"


def test_exhausted_bench_and_maximum_changes_leave_short_team_without_doubts():
    fixture,ratings,assignments,rules = scenario()
    ratings[3].update(vt90=None,sv_reason=SHORT_APPEARANCE_SV)
    rules["max_substitutions"]=1
    prepared,doubts,_ = automatic_fixture(fixture,ratings,assignments,{},set(),rules)
    report = calculate_fixture(prepared,ratings,assignments,rules)
    assert not doubts and report["complete"]
    assert len(report["home"]["players"])==10
    assert len(report["home"]["substitutions"])==1
    assert len(report["home"]["short_team"])==1
    assert report["home"]["original_total"]==66


def test_captain_is_replaced_by_vice_for_confirmed_sv_only():
    fixture,ratings,assignments,rules = scenario()
    fixture["home"].update(captain_key="0-home-1",vice_captain_key="0-home-0",total=67)
    rules["modifiers"]["captain"]={"enabled":True,"bands":[{"minimum":6,"points":1},{"minimum":6.4,"points":2}],"target":"self"}
    fixture["away"].update(captain_key="0-away-0",total=67)
    report = calculate_fixture(fixture,ratings,assignments,rules)
    assert report["complete"],report["issues"]
    assert report["home"]["original_modifier_total"]==1
    assert report["home"]["simulated_modifier_total"]==2
    assert report["home"]["modifier_details"]["original"][0]["detail"]=="Bacco 2"
    assert report["home"]["modifier_details"]["simulated"][0]["detail"]=="Araldo 1"


def test_mantra_resolves_the_vt90_lineup_with_its_own_rules():
    from test_league_mantra_api import mantra_export
    content,_,ratings = mantra_export()
    fixture = parse_league_file(content,"mantra.xlsx")["fixtures"][0]
    assignments = {p["key"]:int(p["name"].split()[-1]) for side in ("home","away") for p in fixture[side]["players"]}
    ratings[11].update(vt90=None,sv_reason=SHORT_APPEARANCE_SV)
    rules = {**Rules().model_dump(),"game_mode":"mantra"}
    report = calculate_fixture(fixture,ratings,assignments,rules)
    assert report["complete"],report["issues"]
    assert report["home"]["original_total"]==66
    assert report["home"]["substitutions"][0]["out_key"]=="0-home-10"
    assert report["home"]["substitutions"][0]["in_key"]=="0-home-11"
    assert all(p.get("mantra_position") for p in report["home"]["players"])


def test_new_mantra_adaptation_malus_is_applied_when_source_fv_already_includes_source_maluses():
    from test_league_mantra_modifiers import fixture as mantra_fixture, rules as mantra_rules
    f,assignments,ratings = mantra_fixture(True,"3-4-1-2")
    ratings[assignments["home8"]].update(vt90=None,sv_reason=SHORT_APPEARANCE_SV)
    f["home"]["players"].append({"key":"extra","name":"extra","role":"D","mantra_roles":"DC",
                                "bench":True,"appearance":"played","vote":6,"fantasy_vote":6})
    assignments["extra"]=23
    ratings[23]={"player":"extra","classic_role":"D","vt90":7}
    report = calculate_fixture(f,ratings,assignments,mantra_rules(
        game_mode="mantra",mantra_substitution_mode="easy",mantra_penalty_in_fantasy=True))
    assert report["complete"],report["issues"]
    assert report["home"]["original_total"]==66
    assert report["home"]["simulated_total"]==76
    extra = next(p for p in report["home"]["players"] if p["key"]=="extra")
    assert extra["mantra_penalty"]==1 and extra["event_bonus_points"]==0


def test_defense_modifier_uses_each_eleven_independently():
    fixture,ratings,assignments,rules = scenario()
    fixture["home"]["players"][4]["role"]="D"
    fixture["home"].update(formation="4-3-3",total=67)
    ratings[5]["classic_role"]="D"
    rules["modifiers"]["defense"]={"enabled":True,"include_goalkeeper":True,"target":"self",
                                  "bands":[{"minimum":6,"points":1},{"minimum":6.6,"points":3}]}
    report = calculate_fixture(fixture,ratings,assignments,rules)
    assert report["complete"],report["issues"]
    assert report["home"]["original_modifier_total"]==1
    assert report["home"]["simulated_modifier_total"]==3
    assert report["home"]["original_total"]==67
    assert report["home"]["simulated_total"]==75

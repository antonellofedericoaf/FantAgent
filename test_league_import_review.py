"""General import regressions: explicit abbreviations, faint badges and bench relevance."""
import copy
import unittest
from PIL import Image,ImageDraw
from app.services.league_player_matcher import suggest
from app.services.league_screenshot_ocr import _dash_in_badge
from app.services.league_automatic_service import automatic_fixture
from app.services.league_simulation_engine import calculate_fixture

ROLES=["P"]+["D"]*3+["C"]*4+["A"]*3


def fixture_with_bench():
    fixture={"original_score":None}
    assignments,ratings={},{}
    for side in ["home","away"]:
        players=[]
        for i,role in enumerate(ROLES):
            key=side+str(i);pid=len(assignments)+1;assignments[key]=pid
            ratings[pid]={"player":key,"classic_role":role,"vt90":6,"fvt90":6}
            players.append({"key":key,"name":key,"role":role,"bench":False,
                            "appearance":"played","vote":6,"fantasy_vote":6})
        fixture[side]={"name":side,"formation":"3-4-3","total":None,"players":players}
    return fixture,assignments,ratings


RULES={"vote_type":"pure","max_substitutions":3,"substitution_mode":"hybrid",
       "first_goal":66,"goal_interval":4,"home_advantage":0,"office_reserve_mode":"off"}


class ImportReviewTests(unittest.TestCase):
    def test_explicit_two_letter_initial_and_ambiguous_names(self):
        def candidate(pid,name):
            return {"player_id":pid,"player":name,"classic_role":"P","listone_name":None}
        row={"name":"Martinez Jo.","role":"P"}
        self.assertEqual(suggest(row,[candidate(1,"Martinez Josep"),candidate(2,"Sanchez Robert")])[0],1)
        self.assertIsNone(suggest(row,[candidate(1,"Martinez Josep"),candidate(2,"Martinez Jose")])[0])
        self.assertIsNone(suggest({"name":"Martinez Ro.","role":"P"},[candidate(1,"Martinez Josep")])[0])

    def test_explicit_compound_surname_ellipsis_needs_unique_match(self):
        row={"name":"Milinkovic-Savic...","role":"P"}
        a={"player_id":1,"player":"Milinkovic-Savic Vanja","classic_role":"P"}
        b={"player_id":2,"player":"Milinkovic-Savic Vuk","classic_role":"P"}
        self.assertEqual(suggest(row,[a])[0],1)
        self.assertIsNone(suggest(row,[a,b])[0])
        self.assertIsNone(suggest({"name":"Milinkovic...","role":"P"},[a])[0])

    def test_verified_provider_duplicates_follow_existing_merges_only(self):
        from app.services.league_player_identities import verified_links
        rows=[{"player_id":247,"source":"fantacalcio","external_id":"5750"},
              {"player_id":1219,"source":"api_football","external_id":"18967"},
              {"player_id":1826,"source":"api_football","external_id":"18967"}]
        self.assertNotIn(247,verified_links(rows))
        self.assertEqual(verified_links(rows,lambda pid:1219 if pid==1826 else pid)[247],1219)

    def test_faint_dash_requires_real_ink_not_blank_badge(self):
        image=Image.new("RGB",(433,200),"white");draw=ImageDraw.Draw(image)
        draw.rounded_rectangle((180,90,210,110),radius=4,fill="#eef2fc")
        self.assertIsNone(_dash_in_badge(image,173,214,85,115))
        draw.line((193,102,197,102),fill=(195,195,195),width=1)
        self.assertIsNotNone(_dash_in_badge(image,173,214,85,115))
        draw.line((194,96,194,106),fill=(155,155,155),width=1)
        self.assertIsNone(_dash_in_badge(image,173,214,85,115))

    def test_irrelevant_unknown_reserves_do_not_block_hybrid(self):
        f,assignments,ratings=fixture_with_bench()
        f["home"]["players"][1].update(appearance="sv",vote=None,fantasy_vote=None)
        for key,role,state in [("early-attacker","A","unknown"),("defender","D","played"),("late-defender","D","unknown")]:
            f["home"]["players"].append({"key":key,"name":key,"role":role,"bench":True,
                "appearance":state,"vote":6 if state=="played" else None,"fantasy_vote":6 if state=="played" else None})
            assignments[key]=100+len(assignments);ratings[assignments[key]]={"player":key,"classic_role":role,"vt90":6,"fvt90":6}
        working,doubts,_=automatic_fixture(f,ratings,assignments,{},set(),RULES)
        self.assertEqual(doubts,[])
        report=calculate_fixture(working,ratings,assignments,RULES)
        review=report["home"]["lineup_review"]
        self.assertEqual(len(review),14)
        incoming=next(p for p in review if p["key"]=="defender")
        self.assertEqual((incoming["lineup_status"],incoming["entered_for"]),("substitute","home1"))
        outgoing=next(p for p in review if p["key"]=="home1")
        self.assertEqual(outgoing["replaced_by"],"defender")
        self.assertEqual(len([p for p in review if p["counted"]]),11)

    def test_earlier_unknown_same_role_reserve_still_needs_review(self):
        f,assignments,ratings=fixture_with_bench()
        f["home"]["players"][1].update(appearance="sv",vote=None,fantasy_vote=None)
        for key,state in [("first","unknown"),("second","played")]:
            f["home"]["players"].append({"key":key,"name":key,"role":"D","bench":True,
                "appearance":state,"vote":6 if state=="played" else None,"fantasy_vote":6 if state=="played" else None})
            assignments[key]=100+len(assignments);ratings[assignments[key]]={"player":key,"classic_role":"D","vt90":6,"fvt90":6}
        _,doubts,_=automatic_fixture(f,ratings,assignments,{},set(),RULES)
        self.assertEqual([p["key"] for p in doubts],["first"])

    def test_missing_vt90_does_not_make_an_original_starter_leave(self):
        f,assignments,ratings=fixture_with_bench()
        f["home"]["players"].append({"key":"reserve","name":"reserve","role":"P","bench":True,"appearance":"played","vote":7,"fantasy_vote":7})
        assignments["reserve"]=100;ratings[100]={"player":"reserve","classic_role":"P","vt90":7,"fvt90":7}
        ratings.pop(assignments["home0"])
        report=calculate_fixture(f,ratings,assignments,RULES)
        self.assertEqual(report["home"]["substitutions"],[])
        self.assertEqual(next(p for p in report["home"]["lineup_review"] if p["key"]=="reserve")["lineup_status"],"unused_reserve")
        self.assertFalse(report["complete"])


if __name__=="__main__":
    unittest.main()


def test_dash_fantasy_total_is_zero_only_when_explicit_contributions_prove_it():
    import pytest
    from test_league_simulator import export_with_cells
    from app.services.league_file_parser import parse_league_file
    for dash in ("-","–","—"):
        data=export_with_cells({"E6":4,"F6":dash,"H6":-4})
        row=parse_league_file(data,"zero.xlsx")["fixtures"][0]["home"]["players"][0]
        assert row["vote"]==4 and row["fantasy_vote"]==0
    for cells in ({"E6":4,"F6":"-","H6":-3},{"E6":4,"F6":"SV","H6":-4},{"E6":None,"F6":0}):
        with pytest.raises(ValueError):
            parse_league_file(export_with_cells(cells),"incomplete.xlsx")


def test_csv_zero_fantasy_total_matches_excel():
    import csv,io
    from openpyxl import load_workbook
    from test_league_simulator import export_with_cells
    from app.services.league_file_parser import parse_league_file
    data=export_with_cells({"E6":4,"F6":"-","H6":-4})
    book=load_workbook(io.BytesIO(data),data_only=True,read_only=True)
    stream=io.StringIO();csv.writer(stream,delimiter=";").writerows(book.active.values);book.close()
    assert parse_league_file(stream.getvalue().encode(),"zero.csv")["fixtures"]==parse_league_file(data,"zero.xlsx")["fixtures"]

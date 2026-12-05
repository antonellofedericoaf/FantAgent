"""Rules and allocation tests independent of imported providers or vote availability."""
import copy
import itertools
import unittest
from pydantic import ValidationError

from app.services.league_mantra_service import FORMATIONS,allocate_players,minimum_assignment,resolve_mantra,classic_role,parse_roles
from app.services.league_simulation_engine import calculate_fixture
from app.web.league_simulator_routes import Calculation


def rules(**changes):
    return {"vote_type":"pure","first_goal":66,"goal_interval":4,"max_substitutions":3,
            "home_advantage":0,"substitution_mode":"traditional",**changes}


def band_config(**changes):
    return {"enabled":True,"target":"self","include_goalkeeper":True,
            "bands":[{"minimum":0,"points":0},{"minimum":6,"points":1},
                     {"minimum":6.5,"points":3},{"minimum":7,"points":6}],**changes}


def fixture(mantra=False,module="4-3-3"):
    f={"original_score":None}
    assignments,ratings={},{}
    roles=list(FORMATIONS[module]) if mantra else ["P"]+["D"]*4+["C"]*3+["A"]*3
    for side in ("home","away"):
        players=[]
        for i,role in enumerate(roles):
            key=side+str(i);pid=len(assignments)+1;assignments[key]=pid
            classic=classic_role(role) if mantra else role
            p={"key":key,"name":key,"role":classic,"vote":6,"fantasy_vote":6,
               "bench":False,"appearance":"played"}
            if mantra:p["mantra_roles"]=role
            players.append(p)
            ratings[pid]={"player":key,"classic_role":classic,"vt90":7,"fvt90":7,
                          "inputs":dict(gol_totali=0,assist_totali=0,rigori_sbagliati=0,
                                        ammonizioni=0,espulsioni_totali=0)}
        f[side]={"name":side,"formation":module,"total":None,"players":players}
    return f,assignments,ratings


class MantraAllocationTests(unittest.TestCase):
    def test_all_eleven_schemas_have_a_valid_native_lineup(self):
        for module in FORMATIONS:
            with self.subTest(module=module):
                f,_,_=fixture(True,module)
                lineup=resolve_mantra(f["home"])
                self.assertEqual(lineup["issues"],[])
                self.assertEqual(len(lineup["players"]),11)
                self.assertEqual(sum(p["mantra_penalty"] for p in lineup["players"]),0)

    def test_hungarian_minimum_matches_brute_force(self):
        for costs in ([[1,0,9],[0,2,9],[4,2,0]],[[1,0,9],[0,2,9]],[[1000,0],[1000,1]]):
            n=len(costs[0])
            expected=min(sum(costs[i][j] for i,j in enumerate(perm))
                         for perm in itertools.permutations(range(n),len(costs)))
            answer=minimum_assignment(costs)
            self.assertEqual(None if expected>=1000 else expected,None if answer is None else answer[0])

    def test_basic_keeps_module_but_master_prefers_earlier_bench_combination(self):
        f,_,_=fixture(True)
        team=f["home"]
        team["players"][5].update(appearance="sv",vote=None,fantasy_vote=None)
        for key,role in (("earlier","E"),("later","M")):
            team["players"].append({"key":key,"name":key,"role":"C","mantra_roles":role,
                                    "bench":True,"appearance":"played","vote":6,"fantasy_vote":6})
        basic=resolve_mantra(team,mantra_substitution_mode="basic")
        master=resolve_mantra(team,mantra_substitution_mode="master")
        easy=resolve_mantra(team,mantra_substitution_mode="easy")
        self.assertEqual(basic["substitutions"][0]["in"],"later")
        self.assertEqual(easy["substitutions"][0]["in"],"later")
        self.assertEqual(master["substitutions"][0]["in"],"earlier")
        self.assertNotEqual(master["formation"],"4-3-3")

    def test_goalkeeper_has_priority_with_one_change_left(self):
        f,_,_=fixture(True)
        team=f["home"]
        for index in (0,5):team["players"][index].update(appearance="sv",vote=None,fantasy_vote=None)
        for key,role in (("midfielder","M"),("keeper","POR")):
            team["players"].append({"key":key,"name":key,"role":classic_role(role),"mantra_roles":role,
                                    "bench":True,"appearance":"played","vote":6,"fantasy_vote":6})
        lineup=resolve_mantra(team,max_substitutions=1)
        self.assertEqual([s["in"] for s in lineup["substitutions"]],["keeper"])
        self.assertEqual(len(lineup["players"]),10)

    def test_easy_applies_adapted_malus_and_unknowns_are_not_substituted(self):
        f,_,_=fixture(True,"3-4-1-2")
        team=f["home"]
        team["players"][8].update(appearance="sv",vote=None,fantasy_vote=None)
        team["players"].append({"key":"extra","name":"extra","role":"D","mantra_roles":"DC",
                                "bench":True,"appearance":"played","vote":6,"fantasy_vote":6})
        lineup=resolve_mantra(team,mantra_substitution_mode="easy")
        self.assertEqual(len(lineup["players"]),11)
        self.assertEqual(sum(p["mantra_penalty"] for p in lineup["players"]),1)
        team["players"][8]["appearance"]="unknown"
        lineup=resolve_mantra(team,mantra_substitution_mode="easy")
        self.assertEqual(lineup["substitutions"],[])
        self.assertTrue(any("Presenza" in issue for issue in lineup["issues"]))

    def test_initial_forbidden_positions_and_4141_w_t_exception(self):
        from app.services.league_mantra_service import slot_cost
        self.assertEqual(slot_cost("DD","DS","4-3-3",True),1000)
        self.assertEqual(slot_cost("DD","DS","4-3-3",False),1)
        self.assertEqual(slot_cost("W","T","4-1-4-1"),1000)
        self.assertEqual(slot_cost("T","E/W","4-1-4-1"),1000)
        self.assertEqual(slot_cost("W","T","3-4-1-2"),1)

    def test_duplicate_fixed_positions_and_missing_roles_do_not_complete(self):
        f,_,_=fixture(True)
        team=f["home"]
        team["players"][1]["mantra_slot"]=1
        team["players"][2]["mantra_slot"]=1
        self.assertIsNone(allocate_players(team["players"],"4-3-3",fixed_slots=True))
        team["players"][1]["mantra_roles"]=""
        self.assertTrue(resolve_mantra(team)["issues"])


class ModifierTests(unittest.TestCase):
    def test_defense_recomputed_separately_and_no_rounded_threshold(self):
        f,a,r=fixture()
        mods={"defense":band_config()}
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual(report["home"]["original_modifier_total"],1)
        self.assertEqual(report["home"]["simulated_modifier_total"],6)
        self.assertEqual((report["home"]["original_total"],report["home"]["simulated_total"]),(67,83))
        for p in f["home"]["players"][:5]:
            p["vote"]=p["fantasy_vote"]=6.5
        f["home"]["players"][0]["vote"]=f["home"]["players"][0]["fantasy_vote"]=6.499
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],1)

    def test_goalkeeper_points_can_apply_to_opponent(self):
        f,a,r=fixture()
        mods={"goalkeeper":band_config(target="opponent")}
        f["away"]["players"][0]["vote"]=f["away"]["players"][0]["fantasy_vote"]=5
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],0)
        self.assertEqual(report["away"]["original_modifier_total"],1)

    def test_midfield_pads_smaller_reparto_with_configured_vote(self):
        f,a,r=fixture()
        p=f["away"]["players"][5];p["role"]="D";r[a[p["key"]]]["classic_role"]="D"
        mods={"midfield":{"enabled":True,"missing_vote":5,"bands":[{"minimum":1,"winner":2,"loser":-1}]}}
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],2)
        self.assertEqual(report["away"]["original_modifier_total"],-1)

    def test_attack_needs_event_evidence_even_when_bonus_net_is_zero(self):
        f,a,r=fixture()
        mods={"attack":band_config()}
        for p in f["home"]["players"][-3:]:
            r[a[p["key"]]]["inputs"]={}
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertFalse(report["complete"])
        self.assertTrue(any("gol/assist" in issue for issue in report["issues"]))
        for p in f["home"]["players"][-3:]:p["attack_event"]=False
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],3)
        f["home"]["players"][-1]["attack_event"]=True
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],2)

    def test_fairplay_does_not_infer_absent_cards_from_missing_data(self):
        f,a,r=fixture()
        mods={"fair_play":True,"fair_play_points":1}
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],1)
        r[a["home0"]]["inputs"]={}
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertFalse(report["complete"])
        f["home"]["players"][0]["has_cards"]=True
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],0)

    def test_office_reserve_excluded_from_all_full_eleven_modifiers(self):
        f,a,r=fixture()
        f["home"]["players"][0].update(appearance="sv",vote=None,fantasy_vote=None)
        mods={"fair_play":True,"fair_play_points":1,"performance":band_config()}
        report=calculate_fixture(f,r,a,rules(modifiers=mods,office_reserve_mode="unlimited"))
        self.assertEqual(report["home"]["original_modifier_total"],0)

    def test_captain_vice_and_bonus_doubling(self):
        f,a,r=fixture()
        f["home"].update(captain_key="home0",vice_captain_key="home1")
        f["away"].update(captain_key="away0")
        p=f["home"]["players"][0];p["fantasy_vote"]=9
        mods={"captain":band_config(),"captain_double_bonus":True}
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],4)
        self.assertEqual(report["home"]["simulated_modifier_total"],9)
        p.update(appearance="sv",vote=None,fantasy_vote=None)
        report=calculate_fixture(f,r,a,rules(modifiers=mods))
        self.assertEqual(report["home"]["original_modifier_total"],1)

    def test_d_factor_selects_five_eligible_with_at_least_three_defenders(self):
        f,a,r=fixture(True,"3-5-2")
        mods={"d_factor":band_config()}
        report=calculate_fixture(f,r,a,rules(game_mode="mantra",modifiers=mods))
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual(report["home"]["original_modifier_total"],1)
        self.assertEqual(report["home"]["simulated_modifier_total"],6)

    def test_manual_adjustments_are_explicit_and_declared_total_checked_after_modifiers(self):
        f,a,r=fixture()
        f["home"].update(original_adjustment=2,simulated_adjustment=3,total=68)
        report=calculate_fixture(f,r,a,rules())
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual((report["home"]["original_total"],report["home"]["simulated_total"]),(68,80))

    def test_rule_validation_rejects_nonfinite_unsorted_and_incompatible_groups(self):
        for options in [
            {"game_mode":"mantra","rules":{"modifiers":{"defense":band_config()}}},
            {"game_mode":"classic","rules":{"modifiers":{"d_factor":band_config()}}},
            {"game_mode":"mantra","rules":{"modifiers":{"d_factor":band_config(),"performance":band_config()}}},
            {"rules":{"modifiers":{"defense":band_config(bands=[{"minimum":6,"points":1},{"minimum":5,"points":0}])}}},
            {"team_corrections":{"0-home":{"original_adjustment":float("nan")}}},
        ]:
            with self.subTest(options=options),self.assertRaises(ValidationError):
                Calculation.model_validate({"season":"2026-2027","round":9,**options})


    def test_mantra_adapted_penalty_is_applied_exactly_once(self):
        for included in (False,True,None):
            f,a,r=fixture(True,"3-4-1-2")
            team=f["home"]
            team["players"][8].update(appearance="sv",vote=None,fantasy_vote=None)
            team["players"].append({"key":"extra","name":"extra","role":"D","mantra_roles":"DC",
                                    "bench":True,"appearance":"played","vote":6,
                                    "fantasy_vote":5 if included else 6})
            a["extra"]=23
            r[23]={"player":"extra","classic_role":"D","vt90":7,"fvt90":7}
            report=calculate_fixture(f,r,a,rules(game_mode="mantra",mantra_substitution_mode="easy",
                                                mantra_penalty_in_fantasy=included))
            if included is None:
                self.assertFalse(report["complete"])
            else:
                self.assertTrue(report["complete"],report["issues"])
                self.assertEqual((report["home"]["original_total"],report["home"]["simulated_total"]),(65,76))
                player=next(p for p in report["home"]["players"] if p["key"]=="extra")
                self.assertEqual(player["delta"],1)

    def test_captain_doubling_requires_source_penalty_when_mantra_fv_includes_it(self):
        f,a,r=fixture(True,"3-4-1-2")
        team=f["home"];team["captain_key"]="extra";f["away"]["captain_key"]="away0"
        team["players"][8].update(appearance="sv",vote=None,fantasy_vote=None)
        extra={"key":"extra","name":"extra","role":"D","mantra_roles":"DC",
               "bench":True,"appearance":"played","vote":6,"fantasy_vote":5}
        team["players"].append(extra);a["extra"]=23
        r[23]={"player":"extra","classic_role":"D","vt90":7,"fvt90":7}
        config=rules(game_mode="mantra",mantra_substitution_mode="easy",mantra_penalty_in_fantasy=True,
                     modifiers={"captain":band_config(bands=[{"minimum":0,"points":0}]),"captain_double_bonus":True})
        report=calculate_fixture(f,r,a,config)
        self.assertFalse(report["complete"])
        extra["mantra_source_penalty"]=1
        report=calculate_fixture(f,r,a,config)
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual((report["home"]["original_total"],report["home"]["simulated_total"]),(65,76))


    def test_missing_vt90_captain_does_not_promote_vice(self):
        f,a,r=fixture()
        f["home"].update(captain_key="home0",vice_captain_key="home1")
        f["away"]["captain_key"]="away0"
        r[a["home0"]]["vt90"]=None
        report=calculate_fixture(f,r,a,rules(modifiers={"captain":band_config()}))
        self.assertFalse(report["complete"])
        self.assertEqual(report["home"]["simulated_modifier_total"],0)
        self.assertTrue(any("capitano home0" in issue for issue in report["issues"]))

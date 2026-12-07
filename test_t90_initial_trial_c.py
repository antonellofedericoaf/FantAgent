"""Behavioral checks for the isolated initial-price C simulation."""
from copy import deepcopy
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/"tools"))
from app.services.t90_initial_trial_features import (senior_spell, observed_metric, classify_availability,
    healthy_usage, build_trial_features, TRIAL_FEATURES)
from simulate_t90_initial_c import ConstrainedPrice

class InitialTrialCTests(unittest.TestCase):
    def setUp(self):
        self.target = {"player_id":1,"api_player_id":100,"role":"A","league_id":135,"team_id":10,
            "cutoff":"2026-08-22","profile":{"birth":{"date":"2000-01-01"}},"preseason":True}
        self.spell = {"league":{"id":135,"season":2025,"name":"Serie A"},"team":{"id":10},
            "games":{"minutes":1800,"lineups":20,"appearences":25,"rating":"7.0"},
            "goals":{"total":10,"assists":5},"passes":{"key":20},"shots":{"on":25}}
        self.inputs = {"histories":{100:[self.spell]},"injuries":{},"team_games":{(135,10):38},
            "team_goals":{},"team_strength":{(135,10):.8},
            "league_meta":{135:{"league":{"type":"League"},"country":{"name":"Italy"},
                "seasons":[{"year":2025,"end":"2026-05-30"}]}}}

    def test_summer_cups_youth_and_future_history_are_not_senior_evidence(self):
        self.assertTrue(senior_spell(self.spell,self.inputs["league_meta"],"2026-08-22"))
        for name in ("Premier League - Summer Series","U21 Premier League","Primavera 1","Club Friendlies"):
            bad = deepcopy(self.spell);bad["league"]["name"] = name
            self.assertFalse(senior_spell(bad,self.inputs["league_meta"],"2026-08-22"),name)
        self.assertFalse(senior_spell(self.spell,self.inputs["league_meta"],"2026-01-01"))
        cup = deepcopy(self.inputs["league_meta"]);cup[135]["league"]["type"] = "Cup"
        self.assertFalse(senior_spell(self.spell,cup,"2026-08-22"))

    def test_a_missing_spell_does_not_erase_observed_goals(self):
        missing = deepcopy(self.spell);missing["goals"]["total"] = None
        self.assertEqual(observed_metric([self.spell,missing],"goals","total"),(10.,1800.))
        self.assertEqual(observed_metric([missing],"goals","total"),(None,0.))

    def test_absence_and_medical_status_are_not_technical_bench_decisions(self):
        self.assertEqual(classify_availability(False,False,None),"unknown")
        self.assertEqual(classify_availability(False,False,None,medical=True),"medical")
        self.assertEqual(classify_availability(False,False,None,suspended=True),"suspended")
        self.assertEqual(classify_availability(False,True,0),"bench_unused")
        self.assertEqual(classify_availability(True,False,90,medical=True),"starter")
        self.assertEqual(classify_availability(False,True,20,medical=True),"substitute")

    def test_medical_and_unknown_games_do_not_lower_conditional_hierarchy(self):
        summary = {"starter":10,"starter_minutes":[90]*10,"medical":20,"unknown":8}
        value,source = healthy_usage(summary,.25)
        self.assertEqual(value,1.)
        self.assertEqual(source,"observed_when_available")
        summary["bench_unused"] = 10
        self.assertEqual(healthy_usage(summary,.25)[0],.5)
        self.assertEqual(healthy_usage({"starter":2,"medical":30},.25),(.25,"aggregate_fallback"))

    def test_cards_duty_and_unknown_absences_are_not_medical_injuries(self):
        from app.services.t90_initial_trial_features import period_kind
        for label in ("Yellow Cards","Red Card","Suspended"):
            self.assertEqual(period_kind({"type":label}),"suspended")
        for label in ("Unknown","International duty","Personal Reasons"):
            self.assertEqual(period_kind({"type":label}),"unknown")
        self.assertEqual(period_kind({"type":"Hamstring"}),"medical")
        self.inputs["injuries"]={100:[{"type":"Red Card","start":"2026-08-20","end":"2026-08-30"}]}
        self.assertFalse(build_trial_features([self.target],self.inputs,{},{} )[0]["injury"]["injured_at_cutoff"])

    def test_more_goals_or_assists_raise_the_bonus_signal_without_mutating_b(self):
        original = deepcopy(self.inputs)
        row = build_trial_features([self.target],self.inputs,{},{} )[0]
        self.assertEqual(self.inputs,original)
        before = row["trial_features"]
        for key in ("total","assists"):
            changed = deepcopy(self.inputs)
            changed["histories"][100][0]["goals"][key] += 1
            after = build_trial_features([self.target],changed,{},{} )[0]["trial_features"]
            self.assertGreater(after["expected_bonus"],before["expected_bonus"])

    def test_price_production_effects_are_constrained_for_every_role(self):
        rows = []
        for role in ("P","D","C","A"):
            for i in range(12):
                # Include labels negatively correlated with bonus to exercise the constraint.
                rows.append({"role":role,"initial":13-i,"injury":{"injured_at_cutoff":False,"recent_long_return":False},
                    "trial_features":{**{f:1. for f in TRIAL_FEATURES},"expected_bonus":float(i),
                        "healthy_usage":i/12,"market_log":i/4,"conceded_90":i/6}})
        model = ConstrainedPrice(alpha=10).fit(rows)
        for role,parameters in model.artifact().items():
            self.assertGreaterEqual(parameters["effects"]["expected_bonus"],0 if role=="P" else .05-1e-9)
            self.assertLessEqual(parameters["effects"]["conceded_90"],0)
        for row in rows:
            changed = deepcopy(row);changed["trial_features"]["expected_bonus"] += 1.
            self.assertGreaterEqual(float(model.predict([changed])[0]),float(model.predict([row])[0])-1e-9)


class TacticalHistoricalExtensionTests(unittest.TestCase):
    def test_mora_style_c_and_d_in_midfield_keep_their_fantasy_role(self):
        from app.services.t90_initial_trial_extensions import tactical_advantage
        for role,position in [("C","Attacking Midfield"),("C","Right Winger"),("D","Central Midfield")]:
            row={"role":role,"market":{"sub_position":position}}
            self.assertGreater(tactical_advantage(row,[])["score"],0)
            self.assertEqual(row["role"],role)
        self.assertEqual(tactical_advantage({"role":"D","market":{"sub_position":"Left-Back"}},[])["score"],0)
        self.assertEqual(tactical_advantage({"role":"A","market":{"sub_position":"Right Winger"}},[])["score"],0)
        self.assertIsNone(tactical_advantage({"role":"C","market":None},[])["score"])

    def test_an_unplayed_attacking_label_is_not_match_role_evidence(self):
        from app.services.t90_initial_trial_extensions import tactical_advantage
        row={"role":"D","market":None}
        self.assertIsNone(tactical_advantage(row,[{"games":{"minutes":20,"position":"Midfielder"}}])["score"])
        self.assertEqual(tactical_advantage(row,[{"games":{"minutes":1800,"position":"Midfielder"}}])["score"],1.)

    def test_previous_season_is_a_decaying_memory_and_never_uses_future_league_totals(self):
        from app.services.t90_initial_trial_extensions import add_extensions
        base=InitialTrialCTests();base.setUp()
        rows=build_trial_features([base.target],base.inputs,{},{} )
        old=deepcopy(base.inputs)
        old["histories"][100][0]["goals"]["total"]=20
        old["histories"][100][0]["league"]["season"]=2024
        old["league_meta"][135]["seasons"]=[{"year":2024,"end":"2025-05-30"}]
        extended=add_extensions(deepcopy(rows),base.inputs,old)[0]
        self.assertGreater(extended["trial_features"]["expected_bonus_memory"],
                           rows[0]["trial_features"]["expected_bonus"])
        self.assertEqual(extended["trial_features"]["expected_bonus"],rows[0]["trial_features"]["expected_bonus"])
        self.assertGreater(extended["trial_features"]["expected_bonus_adaptive"],rows[0]["trial_features"]["expected_bonus"])
        self.assertLess(extended["trial_features"]["expected_bonus_adaptive"],extended["trial_features"]["expected_bonus_memory"])
        old["league_meta"][135]["seasons"][0]["end"]="2027-05-30"
        rejected=add_extensions(deepcopy(rows),base.inputs,old)[0]
        self.assertEqual(rejected["older_senior_minutes"],0)

    def test_tactical_effect_is_positive_or_neutral_and_capped_at_three_credits(self):
        rows=[]
        for role in ("P","D","C","A"):
            for i in range(12):
                rows.append({"role":role,"initial":i+1,"injury":{"injured_at_cutoff":False,"recent_long_return":False},
                    "trial_features":{**{f:1. for f in TRIAL_FEATURES},"tactical_advantage":i/12}})
        model=ConstrainedPrice(TRIAL_FEATURES+["tactical_advantage"],alpha=1).fit(rows)
        for parameters in model.artifact().values():
            effect=parameters["effects"]["tactical_advantage"]
            self.assertGreaterEqual(effect,0)
            self.assertLessEqual(effect,3+1e-8)


if __name__=="__main__":
    unittest.main()

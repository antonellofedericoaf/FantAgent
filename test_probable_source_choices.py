"""Regression checks for published probabilities and source selection explanations."""
import copy
import unittest
from datetime import datetime, timezone
from app.services.fantamaster_lineup_parser import parse_fantamaster_live
from app.services.probable_source_choices import annotate_source_choices
from app.services.probable_lineup_consensus_service import ProbableLineupConsensusService


def eleven():
    return [{"player": name, "status": "starter"} for name in
            ["Keeper", "DefOne", "DefTwo", "DefThree", "DefFour",
             "MidOne", "MidTwo", "MidThree", "FwdOne", "FwdTwo", "FwdThree"]]


class FantamasterLiveTests(unittest.TestCase):
    def feed(self):
        first, second = copy.deepcopy(eleven()), copy.deepcopy(eleven())
        for item in first + second:
            item["prob"] = 90
        first[8]["prob"] = 55
        return {"last_updated": "27/11/2026 11:20", "players": {}, "day": 13, "lineups": [
            {"home": "Roma", "away": "Milan", "date": "venerdi 27 novembre, 20:45",
             "fm": {"home_mod": "4-3-3", "away_mod": "4-3-3", "home_lineup": first,
                    "away_lineup": second, "home_bench": [{"player": "OtherForward", "prob": 45}],
                    "home_uncertain": [{"player1": "FwdOne", "player2": "OtherForward", "prob1": 55, "prob2": 45}]},
             "sky": {"home_lineup": [{"player": "Unrelated", "prob": 100}]}}]}

    def test_uses_only_own_published_percentages_and_ballots(self):
        rows = parse_fantamaster_live(self.feed())
        team = rows[0]["teams"][0]
        self.assertEqual(team["starters"][8]["published_probability"], 55)
        self.assertEqual(team["signals"][0]["published_probability"], 45)
        self.assertEqual(team["ballots"][0]["second"], "OtherForward")
        self.assertEqual(rows[0]["kickoff_at"], "2026-11-27T20:45:00+01:00")
        self.assertNotIn("Unrelated", [p["player"] for p in team["starters"]])

    def test_missing_and_invalid_probabilities_are_not_invented(self):
        data = self.feed()
        for player, value in zip(data["lineups"][0]["fm"]["home_lineup"], [None, True, 101, -1]):
            player["prob"] = value
        team = parse_fantamaster_live(data)[0]["teams"][0]
        self.assertTrue(all("published_probability" not in p for p in team["starters"][:4]))

    def test_missing_update_time_is_rejected(self):
        data = self.feed()
        data.pop("last_updated")
        with self.assertRaises(ValueError):
            parse_fantamaster_live(data)


class SourceChoiceTests(unittest.TestCase):
    def test_single_difference_is_an_alternative_not_a_published_ballot(self):
        reference = {"formation": "4-3-3", "starters": eleven()}
        changed = eleven()
        changed[8] = {"player": "OtherForward", "status": "starter"}
        annotate_source_choices(reference, [("sky", 1, {"formation": "4-3-3", "starters": changed})])
        detail = reference["starters"][8]["source_details"]["sky"]
        self.assertEqual(detail["selection_status"], "not_selected")
        self.assertEqual(detail["alternatives"][0]["player"], "OtherForward")
        self.assertEqual(detail["alternatives"][0]["basis"], "lineup_difference")

    def test_ambiguous_changes_do_not_get_arbitrary_replacements(self):
        reference = {"formation": "4-3-3", "starters": eleven()}
        changed = eleven()
        changed[8] = {"player": "OtherForward", "status": "starter"}
        changed[9] = {"player": "AnotherForward", "status": "starter"}
        annotate_source_choices(reference, [("sky", 1, {"formation": "4-3-3", "starters": changed})])
        self.assertEqual(reference["starters"][8]["source_details"]["sky"]["alternatives"], [])

    def test_published_ballot_and_bench_percentage_are_preserved(self):
        reference = {"formation": "4-3-3", "starters": eleven()}
        changed = eleven()
        changed[8] = {"player": "OtherForward", "published_probability": 55}
        selection = {"formation": "4-3-3", "starters": changed,
                     "signals": [{"player": "FwdOne", "status": "bench", "published_probability": 45}],
                     "ballots": [{"first": "OtherForward", "second": "FwdOne", "first_probability": 55, "second_probability": 45}]}
        annotate_source_choices(reference, [("fantamaster", 1, selection)])
        detail = reference["starters"][8]["source_details"]["fantamaster"]
        self.assertEqual(detail["published_probability"], 45)
        self.assertEqual(detail["alternatives"][0]["published_probability"], 55)
        self.assertEqual(detail["alternatives"][0]["basis"], "published_ballot")

    def test_bench_probability_does_not_count_as_a_starting_confirmation(self):
        service = ProbableLineupConsensusService(fixture_provider=lambda _: [], official_provider=lambda *_: [])
        changed = eleven()
        changed[8] = {"player":"OtherForward","status":"starter","published_probability":55}
        rows = [("gazzetta",2,{"formation":"4-3-3","starters":eleven()}),
                ("fantamaster",1,{"formation":"4-3-3","starters":changed,
                  "signals":[{"player":"FwdOne","status":"bench","published_probability":45}]})]
        team = service._consensus_team("Roma",rows,2)
        player = next(p for p in team["starters"] if p["player"]=="FwdOne")
        self.assertEqual(player["sources_confirming"],["gazzetta"])
        self.assertEqual(player["source_details"]["fantamaster"]["published_probability"],45)

    def test_qualitative_source_keeps_its_model_weight(self):
        service = ProbableLineupConsensusService(fixture_provider=lambda _: [], official_provider=lambda *_: [])
        team = service._consensus_team("Roma", [("sky", 1, {"formation": "4-3-3", "starters": eleven()})], 1)
        self.assertEqual(team["starters"][0]["source_details"]["sky"]["value"], 90)
        self.assertEqual(team["starters"][0]["probability"], 90)


class SourceAvailabilityTests(unittest.TestCase):
    def test_partial_and_missing_sources_are_per_team_and_not_player_absence(self):
        now = datetime(2026, 11, 27, 10, 30, tzinfo=timezone.utc)
        fixture = {"match_id": 1, "home_team": "Roma", "away_team": "Milan",
                   "kickoff_at": "2026-11-27T19:45:00+00:00", "competition": "Serie A",
                   "status": "scheduled", "season": "2026-2027"}
        source_fixture = {"home_team": "Roma", "away_team": "Milan",
                          "teams": [{"team": "Roma", "formation": "4-3-3", "starters": eleven()},
                                    {"team": "Milan", "formation": "4-3-3", "starters": eleven()[:10]}]}
        fetched = {"sky": {"key": "sky", "status": "ok", "url": "https://example.invalid/sky",
                           "fetched_at": now.isoformat(), "fixtures": [source_fixture]},
                   "corriere": {"key": "corriere", "status": "error", "error": "offline"}}
        service = ProbableLineupConsensusService(clock=lambda: now)
        result = service.build_consensus(fetched, fixtures=[fixture], official=[])
        home, away = result["fixtures"][0]["teams"]
        self.assertEqual(home["source_availability"]["sky"]["status"], "available")
        self.assertEqual(away["source_availability"]["sky"]["status"], "unavailable")
        self.assertEqual(away["source_availability"]["sky"]["reason"], "Formazione incompleta")
        self.assertEqual(home["source_availability"]["corriere"]["status"], "unavailable")
        self.assertEqual(away["coverage"]["eligible_sources"], 0)


if __name__ == "__main__":
    unittest.main()

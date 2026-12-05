"""Round fingerprint regressions: abstain on missing, ambiguous or nonstandard data."""
import unittest
from unittest.mock import patch

from app.services.league_round_detection import detect_round, round_evidence
from test_league_simulator import SimulatorDatabaseCase


def sample():
    players, candidates, records = [], [], []
    names = "Araldo Bacco Cefalo Dante Ermete Fausto Giasone Icaro Lince Morfeo Nereo Orfeo Pegaso Quinto Remo Silvano Teseo Ulisse Veleno Zefiro Diamante Cipresso Vulcano Zircone".split()
    for pid in range(1, 25):
        bonus = [3, -.5, 1, -1, 0, 0][(pid-1) % 6]
        players.append({"key": str(pid), "name": names[pid-1], "role": "C",
                        "appearance": "played", "vote": 6, "fantasy_vote": 6+bonus})
        candidates.append({"player_id": pid, "player": names[pid-1],
                           "classic_role": "C", "source_ids": []})
        for day in (7, 13):
            delta = bonus if day == 7 else 0
            records.append({"player_id": pid, "match_id": day*100+pid, "round": day,
                            "played": True, "minutes": 90, "vt90": 7.3,
                            "fvt90": 7.3+delta, "fantasy_missing": [], "coverage": 1})
    fixture = {"home": {"players": players[:12]}, "away": {"players": players[12:]},
               "league_round": 3, "filename": "today-g13.jpg"}
    return fixture, candidates, records


class RoundFingerprintTests(unittest.TestCase):
    def detect(self, fixture=None, candidates=None, records=None, **kwargs):
        f, c, r = sample()
        return detect_round(f if fixture is None else fixture,
                            c if candidates is None else candidates,
                            r if records is None else records,
                            kwargs.pop("selected_round", 13), 13, **kwargs)

    def test_detects_older_round_without_comparing_editorial_base_votes(self):
        result = self.detect()
        self.assertEqual(result["status"], "different")
        self.assertEqual(result["suggested_round"], 7)
        self.assertEqual(result["evidence"]["score"], 1)
        self.assertEqual(result["latest_round"], 13)
        self.assertTrue(result["is_previous_round"])

    def test_matching_round_is_compatible_not_changed(self):
        result = self.detect(selected_round=7)
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["suggested_round"], 7)

    def test_identical_patterns_are_ambiguous(self):
        f, c, r = sample()
        for row in r:
            if row["round"] == 13:
                source = next(p for s in ("home", "away") for p in f[s]["players"]
                              if p["key"] == str(row["player_id"]))
                row["fvt90"] = row["vt90"]+source["fantasy_vote"]-source["vote"]
        self.assertIsNone(self.detect(f, c, r)["suggested_round"])

    def test_missing_latest_data_is_not_evidence_of_an_old_file(self):
        _, _, rows = sample()
        rows = [{**r, "round": 9} if r["round"] == 13 else r for r in rows]
        self.assertIsNone(self.detect(records=rows)["suggested_round"])
        self.assertIsNone(self.detect(records=[r for r in rows if r["round"] == 7])["suggested_round"])

    def test_small_sample_and_partial_coverage_do_not_identify_round(self):
        _, _, rows = sample()
        self.assertIsNone(self.detect(records=[r for r in rows if r["player_id"] <= 8])["suggested_round"])

    def test_blank_or_explicitly_unknown_votes_are_not_absences(self):
        fixture, _, _ = sample()
        for side in ("home", "away"):
            for p in fixture[side]["players"]:
                p["appearance"] = "unknown"
        result = self.detect(fixture=fixture)
        self.assertIsNone(result["suggested_round"])
        self.assertIsNone(result["evidence"])

    def test_no_distinctive_bonuses_does_not_identify_round(self):
        fixture, _, rows = sample()
        for side in ("home", "away"):
            for p in fixture[side]["players"]:
                p["fantasy_vote"] = p["vote"]
        for r in rows:
            r["fvt90"] = r["vt90"]
        self.assertIsNone(self.detect(fixture=fixture, records=rows)["suggested_round"])

    def test_custom_bonus_rules_can_force_abstention(self):
        fixture, _, _ = sample()
        for side in ("home", "away"):
            for p in fixture[side]["players"]:
                p["fantasy_vote"] += 4
        self.assertIsNone(self.detect(fixture=fixture)["suggested_round"])

    def test_unfinished_and_stale_records_are_excluded(self):
        _, _, rows = sample()
        finished = {r["match_id"] for r in rows if r["round"] == 13}
        self.assertIsNone(self.detect(finished_match_ids=finished)["suggested_round"])
        for r in rows:
            if r["round"] == 7:
                r["is_stale"] = True
        self.assertIsNone(self.detect(records=rows)["suggested_round"])

    def test_duplicate_matches_are_not_evidence(self):
        _, _, rows = sample()
        rows += [{**r, "match_id": r["match_id"]+10000} for r in rows if r["round"] == 7]
        self.assertIsNone(self.detect(records=rows)["suggested_round"])

    def test_short_appearance_can_have_no_editorial_vote(self):
        p = {1: {"appearance": "sv"}}
        evidence = round_evidence(p, {1: {"played": True, "minutes": 5}})
        self.assertEqual(evidence["compared_players"], 0)

    def test_old_local_ids_follow_verified_simulator_identity(self):
        fixture, candidates, rows = sample()
        for c in candidates:
            c["source_ids"] = [c["player_id"]+1000]
        for r in rows:
            r["player_id"] += 1000
        self.assertEqual(self.detect(fixture,candidates,rows)["suggested_round"],7)


class RoundDetectionApiTests(SimulatorDatabaseCase):
    def test_route_uses_private_fixture_and_selected_season(self):
        key = self.upload()
        result = {"status": "uncertain", "suggested_round": None}
        with patch("app.services.league_round_detection.LeagueRoundDetectionService.detect",
                   return_value=result) as detector:
            response = self.client.post(f"/api/league-simulator/{key}/detect-round", json=self.options())
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), result)
            fixture, season, day, learned = detector.call_args.args
            self.assertEqual(fixture["home"]["name"], "Casa test 0")
            self.assertEqual((season,day), ("2026-2027",7))

    def test_other_guest_cannot_read_or_detect_a_private_import(self):
        from fastapi.testclient import TestClient
        from app.web.main import app
        key = self.upload()
        with TestClient(app) as stranger:
            response = stranger.post(f"/api/league-simulator/{key}/detect-round", json=self.options())
        self.assertEqual(response.status_code,404)

    def test_guest_cannot_inspect_other_fixture_or_past_season(self):
        key = self.upload()
        with patch("app.services.league_round_detection.LeagueRoundDetectionService.detect",
                   return_value={"status": "uncertain"}):
            first = self.client.post(f"/api/league-simulator/{key}/detect-round",json=self.options())
            self.assertEqual(first.status_code,200)
            for options in (self.options(match_index=1), self.options(season="2025-2026")):
                response = self.client.post(f"/api/league-simulator/{key}/detect-round",json=options)
                self.assertEqual(response.status_code,401,response.text)

    def test_invalid_selection_rejected_before_detection(self):
        key = self.upload()
        for options in (self.options(round=99),self.options(season="2026-2030")):
            response = self.client.post(f"/api/league-simulator/{key}/detect-round",json=options)
            self.assertEqual(response.status_code,422)

    def test_registered_roles_and_suspended_session(self):
        from app.services.auth_service import AuthService
        result = {"status": "uncertain", "suggested_round": None}
        with patch("app.services.league_round_detection.LeagueRoundDetectionService.detect",
                   return_value=result):
            for uid in (501,502,503):
                self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
                key = self.upload()
                response = self.client.post(f"/api/league-simulator/{key}/detect-round", json=self.options())
                self.assertEqual(response.status_code,200,response.text)
            self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(504))
            response = self.client.post(f"/api/league-simulator/{key}/detect-round", json=self.options())
            self.assertIn(response.status_code,(401,403))

    def test_closed_guest_page_is_enforced(self):
        from sqlalchemy import text
        key = self.upload()
        with self.engine.begin() as c:
            c.execute(text("UPDATE site_access_settings SET pages=CAST(:pages AS jsonb) WHERE id=1"),
                      {"pages": '{"league-simulator":{"guest":false,"basic":true,"premium":true}}'})
        response = self.client.post(f"/api/league-simulator/{key}/detect-round", json=self.options())
        self.assertEqual(response.status_code,401)

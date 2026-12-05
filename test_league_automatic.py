"""Automatic simulator regression tests against an isolated database."""
import copy
from datetime import datetime, timezone
from unittest.mock import patch
import unittest
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.services.auth_service import AuthService
from app.services.league_round_service import summarize_rounds
import test_league_screenshot as screenshot_tests
from test_league_screenshot import image_ratings, draft_document


class AutomaticScreenshotTests(screenshot_tests.ScreenshotApiTests):
    # Exercise automatic mode alongside the inherited manual-mode regression checks.
    def test_auto_computes_without_global_confirmation_and_keeps_snapshot(self):
        key,_ = self.image_upload()
        body = self.options(automatic=True)
        response = self.client.post(f"/api/league-simulator/{key}/calculate",json=body)
        self.assertEqual(response.status_code,200,response.text)
        report = response.json()["results"][0]
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual(report["doubts"],[])
        self.assertEqual(report["home"]["simulated_total"],71.5)
        self.assertGreaterEqual(report["inferred_bonus_count"],22)
        self.assertFalse(report["screenshot_reviewed"])
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/card",
            json={**body,"snapshot_token":report["snapshot_token"]}).status_code,200)
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/card",
            json={**body,"corrections":{"0-home-0":{"fantasy_vote":7}},"snapshot_token":report["snapshot_token"]}).status_code,409)

    def test_only_one_uncertain_player_then_remember_for_next_file(self):
        doc = draft_document()
        doc["fixtures"][0]["home"]["players"][0]["name"] = "Mistero del portiere"
        with patch("app.services.league_screenshot_ocr.parse_screenshot",side_effect=lambda image:copy.deepcopy(doc)):
            key,_ = self.image_upload()
            report = self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True)).json()["results"][0]
            self.assertEqual([r["key"] for r in report["doubts"]],["0-home-0"])
            fixed = self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True,assignments={"0-home-0":1})).json()["results"][0]
            self.assertTrue(fixed["complete"],fixed["issues"])
            second,_ = self.image_upload()
            result = self.client.post(f"/api/league-simulator/{second}/calculate",
                json=self.options(automatic=True)).json()["results"][0]
            self.assertTrue(result["complete"],result["issues"])
            other = TestClient(self.client.app)
            self.addCleanup(other.close)
            third = other.post("/api/league-simulator/upload?filename=test.png",
                content=__import__("test_league_screenshot").screenshot_bytes()).json()["id"]
            result = other.post(f"/api/league-simulator/{third}/calculate",
                json=self.options(automatic=True)).json()["results"][0]
            self.assertEqual([r["key"] for r in result["doubts"]],["0-home-0"])
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT count(*) FROM league_simulator_player_associations")).scalar(),1)

    def test_no_round_ratings_gives_single_notice_without_bonus_questions(self):
        key,_ = self.image_upload()
        candidates,_ = image_ratings()
        with patch("app.services.league_simulation_service.round_catalogue",return_value=(candidates,{})):
            report = self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True,round=13)).json()["results"][0]
        self.assertFalse(report["complete"])
        self.assertIn("Giornata 13",report["availability_notice"])
        self.assertEqual(report["doubts"],[])
        self.assertIsNone(report["home"]["simulated_total"])
        self.assertEqual(len(report["home"]["players"]),11)

    def test_unknown_starter_is_not_silently_substituted_and_only_it_needs_review(self):
        doc = draft_document()
        doc["fixtures"][0]["home"]["players"][0].update(appearance="unknown",fantasy_vote=None)
        with patch("app.services.league_screenshot_ocr.parse_screenshot",return_value=doc):
            key,_ = self.image_upload()
        report = self.client.post(f"/api/league-simulator/{key}/calculate",
            json=self.options(automatic=True)).json()["results"][0]
        self.assertFalse(report["complete"])
        self.assertEqual([r["key"] for r in report["doubts"]],["0-home-0"])
        self.assertEqual(report["home"]["substitutions"],[])
        corrected = self.client.post(f"/api/league-simulator/{key}/calculate",
            json=self.options(automatic=True,corrections={"0-home-0":{"appearance":"played","fantasy_vote":6}})).json()["results"][0]
        self.assertTrue(corrected["complete"],corrected["issues"])

    def test_manual_bonus_overrides_standard_and_invalid_derived_vote_is_visible(self):
        key,_ = self.image_upload()
        report = self.client.post(f"/api/league-simulator/{key}/calculate",
            json=self.options(automatic=True,corrections={"0-home-0":{"confirmed_bonus":1}})).json()["results"][0]
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual(report["home"]["players"][0]["vote"],5)
        self.assertEqual(report["home"]["players"][0]["simulated_fantasy"],7.5)
        error = self.client.post(f"/api/league-simulator/{key}/calculate",
            json=self.options(automatic=True,corrections={"0-home-0":{"confirmed_bonus":20}}))
        self.assertEqual(error.status_code,422)
        self.assertIn("tra 0 e 10",error.text)

    def test_explicit_role_exception_is_remembered_for_the_same_user_only(self):
        doc = draft_document()
        doc["fixtures"][0]["home"]["players"][5]["name"]="Nome diverso"
        candidates,ratings = image_ratings()
        ratings[6]["classic_role"]="A"
        with patch("app.services.league_simulation_service.round_catalogue",return_value=(candidates,ratings)),\
             patch("app.services.league_screenshot_ocr.parse_screenshot",side_effect=lambda image:copy.deepcopy(doc)):
            self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(501))
            key,_ = self.image_upload()
            fixed = self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True,assignments={"0-home-5":6})).json()["results"][0]
            self.assertTrue(fixed["complete"],fixed["issues"])
            second,_ = self.image_upload()
            fixed = self.client.post(f"/api/league-simulator/{second}/calculate",
                json=self.options(automatic=True)).json()["results"][0]
            self.assertTrue(fixed["complete"],fixed["issues"])
            self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(503))
            third,_ = self.image_upload()
            unfixed = self.client.post(f"/api/league-simulator/{third}/calculate",
                json=self.options(automatic=True)).json()["results"][0]
            self.assertFalse(unfixed["complete"])
            self.assertEqual(unfixed["doubts"][0]["key"],"0-home-5")

    def test_automatic_calculation_authorization_and_origin(self):
        for uid,expected in [(None,200),(501,200),(503,200),(502,200)]:
            self.client.cookies.clear()
            if uid:self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(uid))
            key,_ = self.image_upload()
            response=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options(automatic=True))
            self.assertEqual(response.status_code,expected,response.text)
            stranger=TestClient(self.client.app);self.addCleanup(stranger.close)
            self.assertEqual(stranger.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True)).status_code,404)
            self.assertEqual(self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True),headers={"Origin":"https://external.invalid"}).status_code,403)
        self.client.cookies.set(AuthService.COOKIE_NAME,AuthService()._token(504))
        self.assertEqual(self.client.post(f"/api/league-simulator/{key}/calculate",
            json=self.options(automatic=True)).status_code,403)

    def test_one_missing_rating_is_a_visible_doubt_and_not_silently_hidden(self):
        key,_=self.image_upload()
        candidates,ratings=image_ratings()
        del ratings[1]
        with patch("app.services.league_simulation_service.round_catalogue",return_value=(candidates,ratings)):
            response=self.client.post(f"/api/league-simulator/{key}/calculate",json=self.options(automatic=True))
        self.assertEqual(response.status_code,200,response.text)
        report=response.json()["results"][0]
        self.assertFalse(report["complete"])
        self.assertIsNone(report["availability_notice"])
        self.assertEqual(len(report["doubts"]),1)
        doubt=report["doubts"][0]
        self.assertEqual(doubt["key"],"0-home-0")
        self.assertTrue(doubt["missing_vt90"])
        self.assertTrue(any("identità associata" in reason for reason in doubt["reasons"]))

    def test_old_saved_assignment_follows_verified_identity_without_reupload(self):
        key,_=self.image_upload()
        candidates,ratings=image_ratings()
        target={**ratings[1],"player_id":24,"source_ids":[1]}
        candidates=[c for c in candidates if c["player_id"] not in {1,24}]+[target]
        ratings={pid:r for pid,r in ratings.items() if pid not in {1,24}}
        ratings[24]=target
        with patch("app.services.league_simulation_service.round_catalogue",return_value=(candidates,ratings)):
            response=self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True,assignments={"0-home-0":1}))
        self.assertEqual(response.status_code,200,response.text)
        report=response.json()["results"][0]
        self.assertTrue(report["complete"],report["issues"])
        self.assertEqual(report["home"]["players"][0]["player_id"],24)
        self.assertEqual(report["home"]["players"][0]["vt90"],6.5)

    def test_legacy_calibrated_absence_does_not_block_the_single_vt90(self):
        key,_=self.image_upload()
        candidates,ratings=image_ratings()
        for row in ratings.values():
            row["vt90_calibrated"]=None
        with patch("app.services.league_simulation_service.round_catalogue",return_value=(candidates,ratings)):
            report=self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True)).json()["results"][0]
        self.assertTrue(report["complete"],report["issues"])
        self.assertIsNone(report["availability_notice"])
        self.assertEqual(report["doubts"],[])

    def test_team_total_correction_and_malformed_player_patch(self):
        key,_=self.image_upload()
        report=self.client.post(f"/api/league-simulator/{key}/calculate",
            json=self.options(automatic=True,team_corrections={"0-home":{"total":67}})).json()["results"][0]
        self.assertFalse(report["complete"])
        self.assertTrue(any("Totale originale" in s for s in report["issues"]))
        for corrections in [{"not-in-file":{"vote":6}},{"0-home-0":{"appearance":None}}]:
            self.assertEqual(self.client.post(f"/api/league-simulator/{key}/calculate",
                json=self.options(automatic=True,corrections=corrections)).status_code,422)


class RoundDefaultsTests(unittest.TestCase):
    def fixtures(self,number,date,status):
        return [{"payload":{"league":{"round":"Regular Season - "+str(number)},
                "fixture":{"id":number*100+i,"date":date,"status":{"short":status}}},
                 "local_status":None} for i in range(10)]

    def test_latest_elapsed_not_latest_vote_nor_future_round(self):
        rows=self.fixtures(12,"2026-11-23T19:45:00+00:00","FT")+\
             self.fixtures(13,"2026-11-30T19:45:00+00:00","NS")+\
             self.fixtures(14,"2026-12-07T19:45:00+00:00","NS")
        result=summarize_rounds(rows,[11,12],datetime(2026,12,1,tzinfo=timezone.utc))
        self.assertEqual(result["default_round"],13)
        self.assertEqual(result["latest_completed_round"],12)
        self.assertIn("non ancora disponibili",result["round_notice"])

    def test_falls_back_to_available_votes_without_calendar(self):
        result=summarize_rounds([],[5,6,7])
        self.assertEqual(result["default_round"],7)
        self.assertIsNone(result["round_notice"])



class VerifiedIdentityTests(unittest.TestCase):
    def test_reviewed_pairs_use_provider_ids_without_fuzzy_homonym_matching(self):
        from app.services.league_player_identities import verified_links, VERIFIED_IDENTITIES
        rows=[]
        expected={}
        for index,(listone,api) in enumerate(VERIFIED_IDENTITIES):
            rows.extend([{"source":"fantacalcio","external_id":listone,"player_id":10+index},
                         {"source":"api_football","external_id":api,"player_id":100+index}])
            expected[10+index]=100+index
        rows.append({"source":"api_football","external_id":"617","player_id":999})  # Ederson, goalkeeper.
        self.assertEqual(verified_links(rows),expected)
        rows.append({"source":"api_football","external_id":"18967","player_id":888})
        self.assertNotIn(10,verified_links(rows))

if __name__=="__main__":
    unittest.main()

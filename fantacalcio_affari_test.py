"""Focused, offline regressions for Affari evidence and quotation chronology."""
import unittest
from unittest.mock import patch

from app.services.fantacalcio_service import FantacalcioService


class AffariRegressionTests(unittest.TestCase):
    def setUp(self):
        self.service = FantacalcioService()

    def test_youth_team_must_not_match_senior_quote(self):
        self.assertFalse(self.service._team_matches({"team_slug": "inter"}, "Inter U23"))
        self.assertTrue(self.service._team_matches({"team_slug": "inter"}, "Internazionale"))

    def test_heuristic_distribution_is_complete_and_labelled(self):
        result = self.service._assessment(
            {"classic_current": 4, "classic_role": "a"}, {},
            {"played_last_match": False, "recent_starter_rate": 1, "appearances": 8},
        )
        self.assertAlmostEqual(sum(result[k] for k in (
            "increase_probability", "stable_probability", "decrease_probability"
        )), 100)
        self.assertEqual(result["forecast_kind"], "heuristic")
        self.assertFalse(result["calibrated"])
        self.assertLessEqual(result["increase_probability"], 35)

    def test_missing_calendar_is_unknown_not_an_absence(self):
        result = self.service._assessment({"classic_current": 4}, {}, {})
        self.assertEqual(result["confidence"], 0)
        self.assertIsNone(result["expected_qa_change"])
        self.assertFalse(any("Non risulta impiegato" in r for r in result["reasons"]))


    @staticmethod
    def fixture(identifier=1, **changes):
        return {
            "id": identifier, "football_season": "2026-2027",
            "competition_scope": "club", "competition": "Serie A",
            "competition_type": "league", "is_friendly": False,
            "status": "completed", "home_team": "Inter", "away_team": "Milan",
            "kickoff_at": "2026-09-01T18:00:00Z", "date": "01.09.26",
            **changes,
        }

    @staticmethod
    def appearance(match_id=1, source="diretta", **changes):
        return {
            "id": 1, "player_id": 1, "match_id": match_id, "source": source,
            "played": True, "starter": True, "minutes": 90,
            "goals": 1, "assists": 0, "rating": 6.5, **changes,
        }

    def evidence(self, rows, matches, teams=None):
        return self.service._evidence_metrics(
            rows, matches, teams or {1: "Inter"}, "2026-2027",
            as_of="2026-10-01T00:00:00Z",
        )[1]

    def test_senior_official_current_team_season_and_cutoff_only(self):
        matches = [
            self.fixture(),
            self.fixture(2, home_team="Inter U20"),
            self.fixture(3, competition_scope="national"),
            self.fixture(4, is_friendly=True),
            self.fixture(5, football_season="2025-2026"),
            self.fixture(6, home_team="Roma"),
            self.fixture(7, kickoff_at="2026-11-01T18:00:00Z"),
            self.fixture(8, competition="Primavera"),
            self.fixture(9, status="scheduled"),
            self.fixture(10, competition_scope=None),
        ]
        result = self.evidence([self.appearance(m["id"]) for m in matches], matches)
        self.assertEqual(result["appearances"], 1)
        self.assertEqual(result["minutes"], 90)
        self.assertEqual(result["recent_team_matches"], 1)

    def test_source_precedence_is_independent_of_row_order(self):
        matches = [self.fixture(), self.fixture(2, competition="Italy Serie A")]
        rows = [
            self.appearance(source="diretta", minutes=80, goals=2),
            self.appearance(2, "api_football", id=3, minutes=55, goals=0),
            self.appearance(source="sofascore", id=999, minutes=90, goals=9),
        ]
        for order in (rows, list(reversed(rows))):
            result = self.evidence(order, matches)
            self.assertEqual(result["appearances"], 1)
            self.assertEqual(result["minutes"], 55)
            self.assertEqual(result["goals"], 0)
            self.assertEqual(result["sources"], ["api_football"])

    def test_unobserved_player_fixture_is_unknown_with_real_denominator(self):
        matches = [self.fixture(), self.fixture(2, kickoff_at="2026-09-10T18:00:00Z")]
        result = self.evidence([self.appearance()], matches)
        self.assertEqual(result["recent_starter_rate"], 0.5)
        self.assertEqual(result["recent_evidence_coverage"], 0.5)
        self.assertFalse(result["last_match_observed"])

    def test_youth_only_evidence_has_no_fallback(self):
        result = self.evidence(
            [self.appearance()], [self.fixture(home_team="Inter U23")]
        )
        self.assertEqual(result["appearances"], 0)
        self.assertFalse(result["starter_rate_observed"])
        self.assertEqual(result["recent_starter_rate"], 0)
        self.assertFalse(result["last_match_observed"])

    def test_official_fantasy_rating_precedes_system_rating(self):
        result = self.service._assessment(
            {"classic_current": 10}, {"average_rating": 6.2},
            {"average_rating": 9, "rating_source": "api_football"},
        )
        self.assertEqual(result["rating_source"], "fantacalcio")
        self.assertIn("Voto medio 6.20", result["reasons"])

    def test_distribution_for_extreme_prices_and_missing_data(self):
        for qa in (1, 5, 40, 100):
            for played in (None, False, True):
                result = self.service._assessment(
                    {"classic_current": qa, "classic_role": "a"},
                    {"fantasy_average": 9, "appearances": 20},
                    {"played_last_match": played, "recent_starter_rate": 1},
                )
                probabilities = [result[k] for k in (
                    "increase_probability", "stable_probability", "decrease_probability"
                )]
                self.assertTrue(all(0 <= p <= 100 for p in probabilities))
                self.assertAlmostEqual(sum(probabilities), 100)

    def test_deals_excludes_inactive_and_stale_team_or_identity(self):
        from unittest.mock import MagicMock
        class Service(FantacalcioService):
            def latest(self, data_type, season=None, as_of=None):
                if data_type == "quotations":
                    return {"run": {"captured_at": "2026-09-15T00:00:00"}, "rows": [
                        {"external_player_id": n, "player_id": n,
                         "team_slug": "inter", "classic_current": 10}
                        for n in (1, 2, 3, 4, 5)
                    ]}
                return {"run": None, "rows": [
                    {"external_player_id": 1, "player_id": 9,
                     "team_slug": "inter", "fantasy_average": 10}
                ]}
            def _internal_metrics(self, player_ids, season, as_of=None):
                self.selected_ids = player_ids
                return {}
            def _quotation_dataset(self, season, external_player_id=None):
                return [], []
        db = MagicMock()
        query = db.query.return_value.join.return_value
        def active_rows(*conditions):
            self.assertTrue(any(
                "players.status" in str(c) and "ACTIVE" == c.right.value
                for c in conditions if hasattr(c, "right")
            ))
            query.all.return_value = [(1, "Inter"), (3, "Roma"), (4, "Inter U23"), (5, "Inter")]
            return query
        query.filter.side_effect = active_rows
        db.execute.return_value.all.return_value = [("1", 1), ("5", 99)]
        with patch("app.services.fantacalcio_service.SessionLocal", return_value=db):
            service = Service()
            response = service.deals("2026-2027")
        self.assertEqual([r["player_id"] for r in response["rows"]], [1])
        self.assertEqual(response["rows"][0]["fantacalcio_stats"], {})
        self.assertEqual(response["forecast_kind"], "heuristic")


    def test_existing_squad_score_accepts_unknown_evidence_fields(self):
        from app.services.fantacalcio_squad_service import FantacalcioSquadService
        metrics = self.evidence([], [])
        assessment = self.service._assessment({"classic_current": 10}, {}, metrics)
        score, _ = FantacalcioSquadService()._quality_score(
            "a", {}, metrics, None, assessment
        )
        self.assertIsInstance(score, float)
        self.assertFalse(any("Non risulta impiegato" in r for r in assessment["reasons"]))
        self.assertIn("Titolarità recente non disponibile", assessment["reasons"])


class QuotationChronologyTests(unittest.TestCase):
    def setUp(self):
        from app.services.quotation_forecast_service import QuotationForecastService
        self.forecaster = QuotationForecastService

    @staticmethod
    def dataset(count=5):
        runs, snapshots = [], []
        for n in range(1, count + 1):
            timestamp = f"2026-09-{n:02d}T12:00:00"
            runs.append({"id": n, "season": "2026-2027", "captured_at": timestamp})
            snapshots.append({
                "id": n, "run_id": n, "season": "2026-2027",
                "external_player_id": 10, "player_id": 1,
                "captured_at": timestamp, "classic_current": 10 + n,
            })
        return runs, snapshots

    def test_timestamp_preservation_and_no_invented_matchdays(self):
        runs, snapshots = self.dataset(2)
        snapshots[0]["captured_at"] = "2026-09-01T12:01:00"
        result = self.forecaster.transitions(runs, snapshots)[0]
        self.assertEqual(result["from_captured_at"], snapshots[0]["captured_at"])
        self.assertEqual(result["from_import_captured_at"], runs[0]["captured_at"])
        self.assertIsNone(result["from_matchday"])
        self.assertFalse(result["is_round_transition"])
        self.assertEqual(result["gap_status"], "unknown")
        self.assertEqual(result["qa_change"], 1)

    def test_same_day_imports_and_same_matchday_are_not_rounds(self):
        runs, snapshots = self.dataset(3)
        runs[1]["captured_at"] = snapshots[1]["captured_at"] = "2026-09-01T17:00:00"
        for run in runs:
            run["source_matchday"] = 3
        results = self.forecaster.transitions(runs, snapshots)
        self.assertFalse(any(t["is_round_transition"] for t in results))
        self.assertFalse(any(t["eligible_for_backtest"] for t in results))
        self.assertIn("same_day_import", results[0]["flags"])
        self.assertIn("same_matchday", results[1]["flags"])

    def test_real_matchday_and_missing_import_gaps(self):
        runs, snapshots = self.dataset(4)
        for run in runs:
            run["import_metadata"] = {"matchday": run["id"]}
        del snapshots[1]
        results = self.forecaster.transitions(runs, snapshots)
        self.assertEqual(results[0]["missing_imports"], 1)
        self.assertIn("matchday_gap", results[0]["flags"])
        self.assertFalse(results[0]["eligible_for_backtest"])
        self.assertTrue(results[1]["is_round_transition"])

    def test_seasons_players_and_identity_changes_are_isolated(self):
        runs, snapshots = self.dataset(2)
        runs.append({"id": 3, "season": "2025-2026", "captured_at": "2026-01-01"})
        snapshots.append({
            **snapshots[0], "id": 3, "run_id": 3, "season": "2025-2026",
        })
        snapshots.append({**snapshots[0], "id": 4, "external_player_id": 99})
        snapshots[1]["player_id"] = 2
        results = self.forecaster.transitions(runs, snapshots)
        self.assertEqual(len(results), 1)
        self.assertIn("identity_changed", results[0]["flags"])
        self.assertFalse(results[0]["eligible_for_backtest"])

    def test_bad_prices_and_out_of_order_snapshot_are_excluded(self):
        runs, snapshots = self.dataset(3)
        snapshots[1]["classic_current"] = None
        snapshots[1]["captured_at"] = "2026-08-01"
        results = self.forecaster.transitions(runs, snapshots)
        self.assertIn("non_increasing_snapshot_time", results[0]["flags"])
        self.assertTrue(all(not t["eligible_for_backtest"] for t in results))

    def test_time_ordered_backtest_and_baseline_without_future_leakage(self):
        runs, snapshots = self.dataset(8)
        transitions = self.forecaster.transitions(runs, snapshots)
        report = self.forecaster.backtest(transitions)
        self.assertEqual(report["status"], "evaluated")
        self.assertLessEqual(report["training_observed_through"], report["holdout_origin"])
        self.assertEqual(report["unchanged_qa_mae"], 1)
        self.assertEqual(report["candidate_mae"], 0)
        self.assertEqual(report["previous_change_coverage"], 1)
        self.assertFalse(report["calibrated"])
        # Alter only the held-out outcome: training and forecast must stay fixed.
        first_date = report["holdout_from_date"]
        for snapshot in snapshots:
            if snapshot["captured_at"][:10] >= first_date:
                snapshot["classic_current"] += 10
        changed = self.forecaster.backtest(self.forecaster.transitions(runs, snapshots))
        self.assertEqual(changed["training_observed_through"], report["training_observed_through"])
        self.assertEqual(changed["training_transitions"], report["training_transitions"])
        self.assertNotEqual(changed["unchanged_qa_mae"], report["unchanged_qa_mae"])

    def test_backtest_purges_rows_captured_after_holdout_origin(self):
        runs, snapshots = self.dataset(8)
        # Keep import times unchanged, but delay acquisition of the final
        # training row. Import time alone must not admit it to training.
        snapshots[5]["captured_at"] = "2026-09-06T18:00:00"
        report = self.forecaster.backtest(self.forecaster.transitions(runs, snapshots))
        self.assertLessEqual(report["training_observed_through"], report["holdout_origin"])
        self.assertEqual(report["holdout_origin"], "2026-09-06T18:00:00+00:00")

    def test_insufficient_history_is_reported(self):
        runs, snapshots = self.dataset(2)
        report = self.forecaster.backtest(self.forecaster.transitions(runs, snapshots))
        self.assertEqual(report["status"], "insufficient_history")
        self.assertNotIn("candidate_mae", report)


if __name__ == "__main__":
    unittest.main()

"""Behavioral regression and chronological checks; no live DB or downloads."""
import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.connection import Base
from app.database.models import Match, MatchExternalIdentity
from app.services.player_form_service import PlayerFormService
from app.services.serie_a_incremental_form_service import SerieAIncrementalFormService


SEASON = "2025-2026"
SOURCE = "api_football"


def fixture(match_id, day, team="Alpha", **changes):
    return {
        "match_id": match_id, "date": f"2026-01-{day:02}",
        "kickoff_at": f"2026-01-{day:02}T18:00:00Z",
        "football_season": SEASON, "status": "completed",
        "competition_scope": "club", "competition": "Serie A",
        "source": SOURCE, "home_team": team, "away_team": "Opponent",
        **changes,
    }


def appearance(game, player_id=1, rating=7, minutes=90, **changes):
    return {
        **game, "team": game["home_team"],
        "player_id": player_id, "player": f"Player {player_id}",
        "player_status": "ACTIVE", "position": "F",
        "played": minutes > 0, "minutes": minutes,
        "starter": minutes > 0, "rating": rating,
        "goals": 0, "penalty_goals": 0, "assists": 0, "saves": 0,
        "key_passes": 0, "shots_on_target": 0, "tackles": 0,
        "interceptions": 0, "duels_won": 0,
        "passes_attempted": 20, "passes_completed": 16,
        **changes,
    }


class Resolver:
    def league(self, name, season=None):
        return [SimpleNamespace(name="Alpha")]


class Stats:
    def __init__(self, rows):
        self.rows = rows

    def list(self, team_name, **kwargs):
        return copy.deepcopy(self.rows)


def service(games, rows):
    return PlayerFormService(Stats(rows), Resolver(), fixture_loader=lambda season: copy.deepcopy(games))


def metrics(rows, count=5):
    return PlayerFormService._metrics(
        PlayerFormService.__new__(PlayerFormService),
        rows[0]["player_id"], rows[0]["player"], "Alpha", "F", "forward",
        rows, team_match_count=count,
    )


class FormCorrectionsTest(unittest.TestCase):
    def setUp(self):
        self.games = [fixture(i, i) for i in range(1, 6)]

    def test_rating_weight_changes_ranking_against_average_rating_baseline(self):
        rows = [appearance(g, p, rating=r) for g in self.games for p, r in ((1, 6), (2, 8))]
        ranked = service(self.games, rows).rank(SEASON)
        self.assertEqual([r["player_id"] for r in ranked], [2, 1])
        self.assertGreater(ranked[0]["form_score"], ranked[1]["form_score"])
        self.assertGreater(ranked[0]["components"]["average_rating"], ranked[1]["components"]["average_rating"])

    def test_starts_and_playing_rate_use_all_team_fixtures(self):
        rows = [
            appearance(g, minutes=90 if g["match_id"] <= 3 else 0,
                       rating=7 if g["match_id"] <= 3 else None)
            for g in self.games
        ]
        ranked = service(self.games, rows).rank(SEASON)
        self.assertEqual(len(ranked), 1)
        row = ranked[0]
        self.assertEqual((row["matches"], row["team_matches"], row["starts"]), (3, 5, 3))
        self.assertEqual(row["starter_percentage"], 60)
        self.assertEqual(row["minutes_per_game"], 54)
        self.assertEqual(row["playing_probability"], 60)
        self.assertIn("not_calibrated", row["playing_probability_kind"])
        self.assertEqual(row["confidence"], 60)

    def test_missing_fixture_statistics_do_not_extend_window_into_old_appearances(self):
        # All five stats rows are old; the actual latest three fixtures have
        # no stats. Counting only appearances would incorrectly rank him.
        games = [fixture(i, i) for i in range(1, 9)]
        rows = [appearance(g) for g in games[:5]]
        self.assertEqual(service(games, rows).rank(SEASON, window=3), [])

    def test_missing_playing_evidence_is_unknown_with_coverage(self):
        rows = [appearance(g) for g in self.games[:3]]
        result = service(self.games, rows).rank(SEASON)[0]
        self.assertIsNone(result["playing_probability"])
        self.assertEqual(result["playing_coverage"], 60)
        self.assertEqual(result["observed_playing_percentage"], 60)
        self.assertLess(result["confidence"], 100)

    def test_missing_is_not_zero_and_has_no_neutral_component(self):
        missing = [appearance(g, goals=None, assists=None, key_passes=None, shots_on_target=None, rating=None) for g in self.games]
        self.assertEqual(service(self.games, missing).rank(SEASON), [])
        row = metrics(missing)
        self.assertIsNone(row["goals"])
        self.assertIsNone(row["goals_per90"])
        svc = service(self.games, missing)
        svc._score([row])
        self.assertIsNone(row["form_score"])
        self.assertEqual(row["confidence"], 0)
        self.assertTrue(all(v is None for v in row["components"].values()))
        zeros = [appearance(g, rating=None) for g in self.games]
        zero_row = service(self.games, zeros).rank(SEASON)[0]
        self.assertEqual(zero_row["goals_per90"], 0)
        self.assertIsNone(zero_row["components"]["average_rating"])
        self.assertLess(zero_row["confidence"], 100)

    def test_partial_per90_uses_only_minutes_with_observed_metric(self):
        rows = [appearance(g, goals=1 if i == 0 else None) for i, g in enumerate(self.games)]
        row = metrics(rows)
        self.assertEqual(row["goals_per90"], 1)
        self.assertEqual(row["metric_minutes"]["goals_per90"], 90)
        service(self.games, rows)._score([row])
        self.assertLess(row["confidence"], 100)

    def test_pass_accuracy_requires_paired_observations(self):
        rows = [
            appearance(self.games[0], passes_attempted=10, passes_completed=8),
            appearance(self.games[1], passes_attempted=90, passes_completed=None),
        ]
        row = metrics(rows)
        self.assertEqual(row["pass_accuracy"], 80)
        self.assertEqual(row["metric_minutes"]["pass_accuracy"], 90)

    def test_starter_status_does_not_change_performance_score(self):
        rows = [appearance(g, p, starter=(p == 1)) for g in self.games for p in (1, 2)]
        ranked = service(self.games, rows).rank(SEASON)
        self.assertEqual(ranked[0]["form_score"], ranked[1]["form_score"])
        self.assertNotEqual(ranked[0]["starter_percentage"], ranked[1]["starter_percentage"])

    def test_midrank_normalization_resists_outlier_compression(self):
        # Min/max would compress 0, 1, 2 almost to the same score after a 1000 outlier.
        rows = [
            {"role": "forward", "average_rating": rating,
             "minutes": 450, "team_matches": 5}
            for rating in (0, 1, 2, 1000)
        ]
        service([], [])._score(rows)
        scores = [r["components"]["average_rating"] for r in rows]
        self.assertEqual(scores, [12.5, 37.5, 62.5, 87.5])

    def test_small_exposure_is_shrunk_toward_role_mean(self):
        rows = [
            {"role": "forward", "goals_per90": goals,
             "metric_minutes": {"goals_per90": minutes},
             "minutes": minutes, "team_matches": 5}
            for goals, minutes in ((2, 45), (1.5, 450), (0, 450))
        ]
        service([], [])._score(rows)
        # Raw 2/90 from 45 minutes must not outrank sustained 1.5/90.
        self.assertLess(rows[0]["form_score"], rows[1]["form_score"])
        self.assertLess(rows[0]["confidence"], rows[1]["confidence"])

    def test_roles_are_compared_separately(self):
        a = {"role": "forward", "average_rating": 6, "minutes": 450, "team_matches": 5}
        b = {"role": "goalkeeper", "average_rating": 10, "minutes": 450, "team_matches": 5}
        service([], [])._score([a, b])
        self.assertEqual(a["form_score"], b["form_score"])

    def test_minimum_minutes_gate_prevents_cameo_per90_ranking(self):
        rows = [appearance(g, minutes=10, goals=1) for g in self.games]
        self.assertEqual(service(self.games, rows).rank(SEASON), [])

    def test_only_api_senior_season_completed_rows_are_eligible(self):
        games = self.games + [
            fixture(10, 10, source="sofascore"),
            fixture(11, 11, team="Alpha U23"),
            fixture(12, 12, competition_scope="national"),
            fixture(13, 13, football_season="2024-2025"),
            fixture(14, 14, status="scheduled"),
        ]
        rows = [appearance(g) for g in games]
        rows += [
            appearance(g, 2, source="sofascore") for g in self.games
        ] + [
            appearance(g, 3, player_status="INACTIVE") for g in self.games
        ] + [
            appearance(g, 4, team="Beta") for g in self.games
        ] + [
            appearance(g, 5, football_season="2024-2025") for g in self.games
        ]
        result = service(games, rows).rank(SEASON)
        self.assertEqual([r["player_id"] for r in result], [1])
        self.assertEqual(result[0]["team_matches"], 5)
        self.assertEqual(result[0]["minutes"], 450)
        self.assertEqual(result[0]["source"], SOURCE)

    def test_unknown_source_is_rejected_and_zero_data_is_empty(self):
        rows = [appearance(g, source=None) for g in self.games]
        self.assertEqual(service(self.games, rows).rank(SEASON), [])
        self.assertEqual(service([], []).rank(SEASON), [])
        self.assertEqual(SerieAIncrementalFormService(service([], [])).rank(SEASON), [])

    def test_duplicate_provider_rows_do_not_inflate_exposure(self):
        rows = [appearance(g) for g in self.games]
        rows += copy.deepcopy(rows)
        rows += [appearance(g, source="sofascore", rating=10) for g in self.games]
        result = service(self.games, rows).rank(SEASON)[0]
        self.assertEqual(result["matches"], 5)
        self.assertEqual(result["minutes"], 450)
        self.assertEqual(result["average_rating"], 7)

    def test_walk_forward_form_and_trend_do_not_see_future(self):
        # Each target receives precisely the observations available before
        # kickoff. Appending later results must leave the prefix unchanged.
        games = [fixture(i, i) for i in range(1, 16)]
        rows = [
            appearance(g, p, rating=(6 if g["match_id"] <= 5 else 8) if p == 1 else 7)
            for g in games for p in (1, 2)
        ]
        full = service(games, rows)
        for target_day in (6, 9, 11):
            cutoff = f"2026-01-{target_day:02}T00:00:00Z"
            prefix_games = [g for g in games if int(g["date"][-2:]) < target_day]
            prefix_rows = [r for r in rows if int(r["date"][-2:]) < target_day]
            prefix = service(prefix_games, prefix_rows)
            for trend in (None, "rising", "falling"):
                self.assertEqual(
                    full.rank(SEASON, window=3, trend=trend, target_date=cutoff),
                    prefix.rank(SEASON, window=3, trend=trend, target_date=cutoff),
                )
        rising = full.rank(SEASON, window=5, trend="rising", target_date="2026-01-11")
        self.assertEqual([r["player_id"] for r in rising], [1])
        self.assertGreater(rising[0]["trend_delta"], 0)

    def test_target_fixture_itself_is_not_observed(self):
        rows = [appearance(g) for g in self.games]
        result = service(self.games, rows).rank(SEASON, window=4, target_date=self.games[-1]["kickoff_at"])
        self.assertEqual(result[0]["latest_team_fixture_at"], "2026-01-04T18:00:00+00:00")

    def test_reject_invalid_target_date_and_unparseable_matches(self):
        with self.assertRaises(ValueError):
            service(self.games, []).rank(SEASON, target_date="bad")
        games = [fixture(i, i, date="bad", kickoff_at="bad") for i in range(1, 6)]
        self.assertEqual(service(games, [appearance(g) for g in games]).rank(SEASON), [])

    def test_incremental_uses_fixture_denominator_and_keeps_qa_out_of_form(self):
        rows = [
            appearance(g, p, rating=8 if p == 1 else 6)
            for g in self.games for p in (1, 2) if p == 2 or g["match_id"] <= 3
        ]
        svc = service(self.games, rows)
        changed = False
        def snapshot(kind, season, cutoff):
            if kind == "statistics":
                return [{"player_id": 1, "team_slug": "alpha", "average_rating": 1 if changed else 10, "fantasy_average": 30}]
            return [{"player_id": 1, "team_slug": "alpha", "classic_role": "a",
                     "classic_initial": 1, "classic_current": 50 if changed else 2}]
        inc = SerieAIncrementalFormService(svc, snapshot_loader=snapshot)
        initial = inc.rank(SEASON)
        changed = True
        after = inc.rank(SEASON)
        self.assertEqual([(r["player_id"], r["serie_a_score"], r["trend_delta"]) for r in initial],
                         [(r["player_id"], r["serie_a_score"], r["trend_delta"]) for r in after])
        one = next(r for r in after if r["player_id"] == 1)
        self.assertEqual(one["starter_percentage"], 60)
        self.assertIsNone(one["last_match_score"])
        self.assertIsNone(one["expected_bonus"])
        self.assertTrue(one["qa_scenarios"])

    def test_incremental_is_api_only_and_has_no_future_fc_snapshot_leak(self):
        games = [fixture(i, i) for i in range(1, 9)]
        rows = [appearance(g, p, rating=6 + g["match_id"] / 10) for g in games for p in (1, 2)]
        calls = []
        def snapshots(kind, season, cutoff):
            calls.append(cutoff)
            return [{"player_id": 1, "team_slug": "alpha", "captured_at": "2026-01-20",
                     "average_rating": 10, "classic_current": 50}]
        full = SerieAIncrementalFormService(service(games, rows), snapshots)
        prefix = SerieAIncrementalFormService(service(games[:5], rows[:10]), snapshots)
        target = "2026-01-06"
        self.assertEqual(full.rank(SEASON, target_date=target), prefix.rank(SEASON, target_date=target))
        result = full.rank(SEASON, target_date=target)[0]
        self.assertIsNone(result["fantacalcio_rating"])
        self.assertIsNone(result["qa_current"])
        legacy = [appearance(g, source="sofascore") for g in games]
        self.assertEqual(SerieAIncrementalFormService(service(games, legacy), snapshots).rank(SEASON), [])

    def test_incremental_first_observation_has_no_invented_previous_baseline(self):
        svc = service(self.games[:1], [appearance(self.games[0])])
        result = SerieAIncrementalFormService(svc, lambda *args: []).rank(SEASON)[0]
        self.assertIsNone(result["previous_score"])
        self.assertIsNone(result["trend_delta"])
        self.assertEqual(result["trend"], "insufficient_data")
        self.assertLess(result["confidence"], 100)

    def test_legacy_qa_scenarios_remain_descriptive(self):
        quote = {"classic_current": 20, "classic_initial": 25, "classic_role": "a"}
        result = SerieAIncrementalFormService._qa_scenarios(quote, {"appearances": 5})
        self.assertIn("rating_60", result)
        self.assertGreater(result["goal_100"]["projected_qa"], result["rating_55"]["projected_qa"])
        self.assertIsNone(SerieAIncrementalFormService._rating_score(None))
        self.assertEqual(SerieAIncrementalFormService._rating_score(0), 0)
        self.assertEqual(SerieAIncrementalFormService._role("A"), "forward")

    def test_new_metric_coverage_does_not_invent_a_rising_trend(self):
        games = [fixture(i, i) for i in range(1, 11)]
        rows = [
            appearance(g, p, rating=(8 if g["match_id"] > 5 else None) if p == 1 else 6)
            for g in games for p in (1, 2)
        ]
        rising = service(games, rows).rank(SEASON, trend="rising")
        self.assertNotIn(1, [r["player_id"] for r in rising])

    def test_incremental_new_coverage_alone_is_not_a_rising_signal(self):
        games = [fixture(i, i) for i in range(1, 6)]
        rows = [
            appearance(g, p, rating=(8 if g["match_id"] == 5 else None) if p == 1 else 6)
            for g in games for p in (1, 2)
        ]
        inc = SerieAIncrementalFormService(service(games, rows), lambda *args: [])
        one = next(r for r in inc.rank(SEASON) if r["player_id"] == 1)
        self.assertEqual(one["trend_delta"], 0)
        self.assertEqual(one["trend_current_score"], one["previous_score"])
        self.assertNotIn(1, [r["player_id"] for r in inc.rank(SEASON, direction="rising")])
        self.assertIsNotNone(one["form_score"])

    def test_exported_weights_match_performance_scoring_only(self):
        all_weights = PlayerFormService.score_weights()
        self.assertEqual(set(all_weights), set(PlayerFormService.WEIGHTS))
        for role, weights in all_weights.items():
            self.assertAlmostEqual(sum(weights.values()), 1)
            self.assertIn("average_rating", weights)
            self.assertNotIn("starter_percentage", weights)
            self.assertNotIn("minutes_per_game", weights)
        self.assertAlmostEqual(all_weights["forward"]["average_rating"], 0.25 / 0.90)
        with self.assertRaises(ValueError):
            PlayerFormService.score_weights("unknown")

    def test_played_with_unknown_minutes_is_not_a_zero_appearance(self):
        rows = [appearance(g) for g in self.games]
        rows[0]["minutes"] = None
        rows[0]["played"] = True
        result = service(self.games, rows).rank(SEASON)[0]
        self.assertEqual(result["matches"], 5)
        self.assertEqual(result["minutes"], 360)
        self.assertEqual(result["playing_probability"], 100)
        self.assertEqual(result["confidence"], 80)

    def test_default_calendar_sql_includes_missing_stats_and_rejects_legacy(self):
        # Exercise the actual source/identity query against isolated SQLite,
        # including a canonical Diretta match linked to API-Football.
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine)
        with factory() as db:
            for i, source in ((1, SOURCE), (2, "diretta"), (3, "sofascore")):
                db.add(Match(id=i, date=f"2026-01-0{i}", home_team="Alpha",
                             away_team="Opponent", status="completed",
                             football_season=SEASON, competition_scope="club",
                             external_source=source))
            db.add(MatchExternalIdentity(match_id=2, source=SOURCE,
                                        external_id="api-2", matched_by="test"))
            db.commit()
        with patch("app.services.player_form_service.SessionLocal", factory):
            fixtures = PlayerFormService._load_fixtures(service([], []), SEASON)
        self.assertEqual({r["match_id"] for r in fixtures}, {1, 2})
        engine.dispose()


if __name__ == "__main__":
    unittest.main()

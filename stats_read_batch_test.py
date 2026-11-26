"""Isolated SQLite parity and query-count checks; no project database access."""
from collections import Counter
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database.models import (
    Appearance, AppearanceAdvancedStat, Match, MatchTeamLineup, Player, PlayerExternalIdentity, Team,
)
from app.services.api_football_stats_service import ApiFootballStatsService
from app.services.player_form_service import PlayerFormService


SEASON = "2026-2027"
TEAMS = ("Inter", "Milan", "Internazionale")


class Resolver:
    def league(self, name, season=None):
        return [SimpleNamespace(name=name) for name in TEAMS]


class UnbatchedStats(ApiFootballStatsService):
    # Retain the original one-list-call-per-team loading path as a comparator.
    read_batch = None


class DuplicateStats(ApiFootballStatsService):
    def list(self, *args, **kwargs):
        rows = super().list(*args, **kwargs)
        if rows:
            return [{**rows[0], "rating": None}, *rows]
        return rows


class UnbatchedDuplicateStats(DuplicateStats):
    read_batch = None


class ReadBatchTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        tables = [
            Team.__table__, Player.__table__, Match.__table__,
            Appearance.__table__, AppearanceAdvancedStat.__table__,
            MatchTeamLineup.__table__, PlayerExternalIdentity.__table__,
        ]
        Team.metadata.create_all(self.engine, tables=tables)
        self.sessions = sessionmaker(bind=self.engine)
        with self.sessions() as db:
            db.add_all([
                Team(id=1, name="Inter", league="Serie A"),
                Team(id=2, name="Milan", league="Serie A"),
                Team(id=3, name="Inter U23", league="Serie C"),
            ])
            players = [
                (1, "Martinez Lautaro", 1, "api_football", "101"),
                (2, "Opponent Forward", 1, "api_football", "102"),
                (3, "Esposito Francesco Pio", 2, "diretta", "alias"),
                (4, "Martinez Lautaro", 1, "api_football", "404"),
                (5, "Not In Lineup", 1, "api_football", "505"),
                (6, "Empty Raw", 1, "api_football", "606"),
                (7, "Youth Forward", 1, "api_football", "707"),
            ]
            for pid, name, team, source, external in players:
                db.add(Player(
                    id=pid, name=name, team_id=team, external_source=source,
                    external_id=external, position="F", status="ACTIVE",
                ))
            for mid in range(1, 17):
                youth = mid == 15
                db.add(Match(
                    id=mid, date=f"{mid:02d}.11.26",
                    kickoff_at=None if mid == 1 else f"2026-11-{mid:02d}T18:00:00+01:00",
                    home_team="Inter U23" if youth else "Inter",
                    away_team="Milan",
                    football_season="2025-2026" if mid == 16 else SEASON,
                    competition="Friendly" if mid == 14 else "Serie A",
                    competition_scope="national" if mid == 13 else "club",
                    is_friendly=mid == 14, status="completed",
                    external_source="api_football", external_id=str(mid),
                ))
                for pid, *_ in players:
                    if (pid == 7) != youth:
                        continue
                    aid = mid * 100 + pid
                    minutes = 0 if (pid == 3 and mid == 11) else 90
                    db.add(Appearance(
                        id=aid, match_id=mid, player_id=pid,
                        source="api_football", starter=bool(minutes),
                        played=bool(minutes), minutes=minutes,
                        goals=int(pid == 1 and mid >= 8), assists=0,
                    ))
                    db.add(AppearanceAdvancedStat(
                        appearance_id=aid, source="api_football",
                        rating=None if mid == 1 or not minutes else 6 + pid / 10,
                        passes_attempted=20, passes_completed=16,
                        key_passes=pid, shots=3, shots_on_target=2,
                        tackles=1, interceptions=1, duels_won=2,
                        raw_stats={} if pid == 6 else {"touches": 20},
                    ))
                # No lineup for match 12: preserve current-team fallback.
                if mid != 12:
                    sides = {
                        "Inter U23" if youth else "Internazionale": (
                            [(707, "Youth Forward")] if youth else
                            [(101, "Lautaro Martinez"),
                             (303, "Francesco Pio Esposito"), (606, "Empty Raw")]
                        ),
                        "Milan": [] if youth else [
                            (102, "Opponent Forward"), (404, "Martinez Lautaro"),
                        ],
                    }
                    for team, members in sides.items():
                        db.add(MatchTeamLineup(
                            match_id=mid, team_name=team, source="api_football",
                            confirmed=True, raw_data={"players": [
                                {"player": {"id": external, "name": name}}
                                for external, name in members
                            ]},
                        ))
            db.commit()
        with self.sessions() as db:
            fixtures = [{"match_id": m.id, "kickoff_at": m.kickoff_at, "date": m.date,
                         "home_team": m.home_team, "away_team": m.away_team,
                         "football_season": m.football_season, "status": m.status,
                         "competition": m.competition, "competition_scope": m.competition_scope,
                         "source": m.external_source} for m in db.query(Match).all()]
        self.fixture_patch = patch.object(PlayerFormService, "_load_fixtures", return_value=fixtures)
        self.fixture_patch.start()
        self.counts = Counter()
        event.listen(self.engine, "before_cursor_execute", self.count_query)
        self.patcher = patch(
            "app.services.api_football_stats_service.SessionLocal", self.sessions,
        )
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.fixture_patch.stop()
        self.engine.dispose()

    def count_query(self, conn, cursor, statement, parameters, context, many):
        sql = " ".join(statement.lower().split())
        if sql.startswith("select"):
            self.counts["select"] += 1
            if "from matches join appearances" in sql:
                self.counts["source"] += 1

    def test_migrated_identity_owns_lineup_even_with_unrelated_provider_display_name(self):
        with self.sessions() as db:
            db.add(PlayerExternalIdentity(player_id=3, source="api_football", external_id="303"))
            lineup=db.query(MatchTeamLineup).filter(MatchTeamLineup.match_id==2,MatchTeamLineup.team_name=="Internazionale").one()
            items=lineup.raw_data["players"]
            lineup.raw_data={"players":[{**item,"player":{**item["player"],"name":"Opaque display"}} if item["player"]["id"]==303 else item for item in items]}
            db.commit()
        self.counts.clear()
        with ApiFootballStatsService().read_batch(season=SEASON) as reader:
            inter=reader.list("Inter",season=SEASON,limit=1000)
            milan=reader.list("Milan",season=SEASON,limit=1000)
        self.assertIn(3,{row["player_id"] for row in inter if row["match_id"]==2})
        self.assertNotIn(3,{row["player_id"] for row in milan if row["match_id"]==2})
        self.assertEqual(self.counts,Counter(source=1,select=3))

    def test_ownership_ids_names_aliases_and_missing_lineup(self):
        stats = ApiFootballStatsService()
        with stats.read_batch(season=SEASON) as reader:
            inter = reader.list("Inter", season=SEASON, limit=1000)
            milan = reader.list("Milan", season=SEASON, limit=1000)
            aliases = reader.list("Internazionale", season=SEASON, limit=1000)
        self.assertEqual(inter, aliases)
        self.assertEqual(
            {r["player_id"] for r in inter if r["match_id"] == 2}, {1, 3},
        )
        self.assertEqual(
            {r["player_id"] for r in milan if r["match_id"] == 2}, {2, 4},
        )
        self.assertEqual(
            {r["player_id"] for r in inter if r["match_id"] == 12},
            {1, 2, 4, 5},
        )
        self.assertFalse(any(r["player_id"] in {6, 7} for r in inter))
        self.assertEqual(self.counts, Counter(source=1, select=3))

    def test_list_parity_sort_limits_and_player_alias(self):
        stats = ApiFootballStatsService()
        options = [
            {"sort_by": field, "order": order, "limit": limit,
             "player_name": player}
            for field in ("date", "rating", "goals", "player")
            for order in ("asc", "desc")
            for limit, player in ((3, None), (1000, "Lautaro Martinez"))
        ]
        expected = {
            (team, index): stats.list(team, season=SEASON, **option)
            for team in TEAMS for index, option in enumerate(options)
        }
        self.counts.clear()
        with stats.read_batch(season=SEASON) as reader:
            for team in TEAMS:
                for index, option in enumerate(options):
                    self.assertEqual(
                        reader.list(team, season=SEASON, **option),
                        expected[(team, index)],
                    )
        self.assertEqual(self.counts, Counter(source=1, select=3))

    def test_form_rows_scores_windows_trends_and_query_reduction(self):
        for batched, unbatched in (
            (ApiFootballStatsService, UnbatchedStats),
            (DuplicateStats, UnbatchedDuplicateStats),
        ):
            baseline = PlayerFormService(unbatched(), Resolver())
            optimized = PlayerFormService(batched(), Resolver())
            operations = [
                ("_played_rows", {}),
                ("rank", {"role": "forward", "window": 3}),
                ("rank", {"window": 5}),
                ("rank", {"window": 3, "trend": "rising"}),
                ("rank", {"window": 3, "trend": "falling"}),
                ("rank", {"window": 30}),
                ("league_stats", {"sort_by": "rating", "order": "asc", "limit": 7}),
                ("league_aggregate", {"sort_by": "minutes", "order": "asc"}),
                ("league_stats", {"competition": "Serie%", "official_only": True}),
                ("league_aggregate", {"friendlies_only": True}),
            ]
            for name, kwargs in operations:
                with self.subTest(provider=batched.__name__, operation=name, options=kwargs):
                    self.counts.clear()
                    expected = getattr(baseline, name)(SEASON, **kwargs)
                    self.assertEqual(self.counts, Counter(source=3, select=9))
                    self.counts.clear()
                    actual = getattr(optimized, name)(SEASON, **kwargs)
                    self.assertEqual(actual, expected)
                    self.assertEqual(self.counts, Counter(source=1, select=3))
            self.assertTrue(optimized.rank(SEASON, window=3))

    def test_filters_and_mismatched_scope_fall_back_to_fresh_queries(self):
        stats = ApiFootballStatsService()
        for filters in (
            {"competition": "Serie%", "official_only": True},
            {"friendlies_only": True},
            {"official_only": True, "friendlies_only": True},
        ):
            expected = stats.list("Inter", season=SEASON, limit=1000, **filters)
            with stats.read_batch(season=SEASON, **filters) as reader:
                self.assertEqual(
                    reader.list("Inter", season=SEASON, limit=1000, **filters),
                    expected,
                )
        expected = [
            stats.list("Inter", season="2025-2026"),
            stats.list("Inter", season=SEASON, match_id=2),
            stats.list("Inter", season=SEASON, player_id=3),
            stats.list("Inter", season=SEASON, player_id=999),
        ]
        with stats.read_batch(season=SEASON) as reader:
            actual = [
                reader.list("Inter", season="2025-2026"),
                reader.list("Inter", season=SEASON, match_id=2),
                reader.list("Inter", season=SEASON, player_id=3),
                reader.list("Inter", season=SEASON, player_id=999),
            ]
            self.assertEqual(actual, expected)
            with self.assertRaises(ValueError):
                reader.list("Inter", season=SEASON, sort_by="invalid")

    def test_request_lifetime_freshness_mutation_and_exception_cleanup(self):
        stats = ApiFootballStatsService()
        with stats.read_batch(season=SEASON) as reader:
            initial = reader.list("Inter", season=SEASON, limit=1000)
            mutated = reader.list("Inter", season=SEASON, limit=1000)
            mutated[0]["team"] = "changed"
            self.assertEqual(reader.list("Inter", season=SEASON, limit=1000), initial)
            self.assertFalse(hasattr(stats, "_batch_snapshot"))
        self.assertIsNone(reader._batch_snapshot)
        with self.sessions() as db:
            db.query(AppearanceAdvancedStat).filter(
                AppearanceAdvancedStat.appearance_id == 1401,
            ).update({"rating": 9.9})
            db.commit()
        with stats.read_batch(season=SEASON) as fresh:
            updated = fresh.list("Inter", season=SEASON, limit=1000)
        self.assertNotEqual(initial, updated)
        self.assertEqual(reader.list("Inter", season=SEASON, limit=1000), updated)
        with self.assertRaisesRegex(RuntimeError, "stop"):
            with stats.read_batch(season=SEASON) as failed:
                raise RuntimeError("stop")
        self.assertIsNone(failed._batch_snapshot)

    def test_legacy_only_is_excluded_from_rows_scores_and_batch(self):
        with self.sessions() as db:
            db.query(Appearance).update({"source": "sofascore"})
            db.query(AppearanceAdvancedStat).update({"source": "sofascore"})
            db.query(MatchTeamLineup).update({"source": "sofascore"})
            db.commit()
        stats = ApiFootballStatsService()
        self.counts.clear()
        with stats.read_batch(season=SEASON) as reader:
            for team in TEAMS:
                self.assertEqual(reader.list(team, season=SEASON, limit=1000), [])
        self.assertEqual(self.counts["source"], 1)
        self.assertEqual(PlayerFormService(stats, Resolver()).rank(SEASON, window=5), [])

    def test_api_priority_overlap_same_source_join_and_no_double_counts(self):
        stats = ApiFootballStatsService()
        expected = stats.list("Inter", season=SEASON, limit=1000)
        expected_aggregate = stats.aggregate("Inter", season=SEASON)
        with self.sessions() as db:
            db.add(Appearance(
                id=90001, match_id=2, player_id=1, source="sofascore",
                starter=True, played=True, minutes=45, goals=9, assists=3,
            ))
            db.add(AppearanceAdvancedStat(
                appearance_id=90001, source="sofascore", rating=9.9,
                raw_stats={"touches": 999},
            ))
            # A mismatched advanced source on the API appearance must not join.
            db.add(AppearanceAdvancedStat(
                appearance_id=201, source="sofascore", rating=10,
                raw_stats={"touches": 888},
            ))
            db.commit()
        with stats.read_batch(season=SEASON) as reader:
            self.assertEqual(reader.list("Inter", season=SEASON, limit=1000), expected)
            self.assertEqual(reader.aggregate("Inter", season=SEASON), expected_aggregate)
            chosen = [
                row for row in reader.list("Inter", season=SEASON, limit=1000)
                if row["match_id"] == 2 and row["player_id"] == 1
            ]
            self.assertEqual(len(chosen), 1)
            self.assertEqual(chosen[0]["minutes"], 90)
            self.assertEqual(chosen[0]["rating"], 6.1)

    def test_retired_lineups_are_inert_and_active_lineups_remain_authoritative(self):
        stats = ApiFootballStatsService()
        with self.sessions() as db:
            db.query(MatchTeamLineup).filter(MatchTeamLineup.match_id == 2).delete()
            db.commit()
        def ids(team):
            return {row["player_id"] for row in stats.list(team, season=SEASON, match_id=2, limit=1000)}
        expected = {team: ids(team) for team in TEAMS}
        with self.sessions() as db:
            db.add(MatchTeamLineup(match_id=2, team_name="Milan", source="sofascore",
                   raw_data={"players": [{"player": {"id":101,"name":"Wrong Legacy Name"}}]}))
            db.commit()
        self.assertEqual({team: ids(team) for team in TEAMS}, expected)
        with self.sessions() as db:
            db.add(MatchTeamLineup(match_id=2, team_name="Inter", source="api_football",
                   raw_data={"players": [{"player":{"id":101,"name":"Lautaro Martinez"}}]}))
            db.commit()
        self.assertNotIn(2, ids("Inter"))
        self.assertNotIn(2, ids("Milan"))
        with self.sessions() as db:
            db.get(Appearance,202).source="sofascore"
            db.query(AppearanceAdvancedStat).filter(AppearanceAdvancedStat.appearance_id==202).update({"source":"sofascore"})
            db.commit()
        self.assertNotIn(2,ids("Inter"))
        self.assertNotIn(2,ids("Milan"))



if __name__ == "__main__":
    unittest.main()

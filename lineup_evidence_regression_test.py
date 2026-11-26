"""Isolated regressions for the approved Analisi evidence and lineup rules.

Run: .venv/bin/python -m unittest lineup_evidence_regression_test -v
No production database, downloads, roster sync, migrations or snapshots.
"""
from datetime import date, timedelta
from unittest import TestCase, main
from unittest.mock import patch, Mock
from contextlib import ExitStack

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.connection import Base
from app.database.models import (
    Appearance, Match, MatchTeamLineup, Player, PlayerTeamMembership, Team,
)
from app.services.formation_history_service import FormationHistoryService
from app.services.starter_prediction_service import StarterPredictionService
from app.services.probable_lineup_service import ProbableLineupService
from app.services.recent_probable_lineup_service import RecentProbableLineupService
from app.services.team_analysis_service import TeamAnalysisService


class EvidenceTests(TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.sessions()
        self.teams = {}
        for name in ("Inter", "Inter U20", "Inter U23", "Italia U20", "Rival"):
            team = Team(name=name)
            self.db.add(team)
            self.db.flush()
            self.teams[name] = team
        self.young = self.player("Young Forward", "Inter", "forward")
        self.senior = self.player("Senior Forward", "Inter", "forward")
        self.member(self.young, "Inter")
        self.member(self.senior, "Inter")
        self.target = self.match("target", "20.09.26", status="scheduled")
        for index, day in enumerate((19, 18, 17, 16, 15)):
            match = self.match(f"senior-{index}", f"{day:02d}.09.26")
            self.appearance(self.young, match, starter=False, minutes=5 if index == 0 else 0)
            self.appearance(self.senior, match)
            self.lineup(match, "3-1-4-2" if index == 0 else "3-5-2")
        self.db.commit()
        self.stack = ExitStack()
        for module in ("starter_prediction_service", "formation_history_service"):
            self.stack.enter_context(patch(
                f"app.services.{module}.SessionLocal", self.sessions,
            ))
        self.stack.enter_context(patch(
            "app.services.starter_prediction_service.PlayerAvailabilityService.current_statuses",
            return_value={},
        ))
        self.stack.enter_context(patch(
            "app.services.starter_prediction_service.PlayerInjuryRepository.find",
            return_value=[],
        ))
        self.stack.enter_context(patch('app.services.serie_a_eligibility_service.SerieAEligibilityService.statuses', return_value={}))
        self.stack.enter_context(patch('app.database.connection.engine', self.engine))
        self.addCleanup(self.stack.close)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)

    def player(self, name, team, position, source="diretta"):
        player = Player(name=name, team_id=self.teams[team].id, position=position,
                        status="ACTIVE", external_source=source, external_id=name + source)
        self.db.add(player)
        self.db.flush()
        return player

    def member(self, player, team, start=date(2026, 7, 1), end=None):
        self.db.add(PlayerTeamMembership(
            player_id=player.id, team_id=self.teams[team].id,
            source="diretta", first_seen_on=start, last_seen_on=end,
        ))
        self.db.flush()

    def match(self, identity, day, home="Inter", away="Rival", season="2026-2027",
              competition="Serie A", scope="club", source="diretta",
              status="completed", friendly=False):
        match = Match(
            external_id=identity, external_source=source, date=day,
            football_season=season, competition=competition, competition_scope=scope,
            home_team=home, away_team=away, status=status, is_friendly=friendly,
        )
        self.db.add(match)
        self.db.flush()
        return match

    def appearance(self, player, match, starter=True, minutes=90, source="diretta"):
        self.db.add(Appearance(
            player_id=player.id, match_id=match.id, starter=starter,
            played=minutes > 0, minutes=minutes, source=source,
            on_bench=not starter and minutes == 0,
        ))
        self.db.flush()

    def lineup(self, match, formation, team="Inter", source="api_football", players=None):
        self.db.add(MatchTeamLineup(
            match_id=match.id, team_name=team, source=source,
            formation=formation, confirmed=True, raw_data={"players": players or []},
        ))
        self.db.flush()

    def predict(self, **kwargs):
        return StarterPredictionService().predict(
            "Inter", season="2026-2027", target_external_match_id="target",
            include_no_data=True, **kwargs,
        )

    def history(self, **kwargs):
        return FormationHistoryService().predict(
            "Inter", season="2026-2027", target_external_match_id="target",
            supported=ProbableLineupService.FORMATIONS, **kwargs,
        )

    def test_inter_like_contamination_has_no_recent_fallback(self):
        for index, team in enumerate(("Inter U20", "Inter U23", "Italia U20")):
            match = self.match(
                f"contaminated-{index}", "19.09.26", home=team,
                scope="national" if team == "Italia U20" else "club",
            )
            self.appearance(self.young, match)
        self.db.commit()
        with patch("app.services.probable_lineup_service.ProbableLineupService._prediction_candidates",
                   wraps=ProbableLineupService._prediction_candidates), patch(
                       "app.services.tactical_role_service.TacticalRoleService.find_for_players",
                       return_value=[{
                           "player_id": self.young.id, "primary_position": "centre_forward",
                           "positions": ["centre_forward"], "source": "manual",
                       }, {
                           "player_id": self.senior.id, "primary_position": "centre_forward",
                           "positions": ["centre_forward"], "source": "manual",
                       }],
                   ):
            result = RecentProbableLineupService().select(
                "Inter", season="2026-2027", target_external_match_id="target",
                formation="3-5-2",
            )
        self.assertNotIn(self.young.id, {row["player_id"] for row in result["starters"]})
        self.assertIn(self.senior.id, {row["player_id"] for row in result["starters"]})
        self.assertTrue(result["shortages"])
        young = next(row for row in self.predict() if row["player_id"] == self.young.id)
        self.assertEqual(young["sample_size"], 5)
        self.assertEqual(young["current_team_starts_5"], 0)
        self.assertEqual(young["current_team_minutes_5"], 5)
        self.assertEqual(young["current_team_appearances_5"], 1)
        self.assertEqual(young["evidence"]["eligible_team_matches"], 5)

    def test_cutoff_season_competition_and_legacy_are_excluded(self):
        invalid = [
            self.match("after", "21.09.26"),
            self.match("target-copy", "20.09.26", source="api_football"),
            self.match("other-season", "14.09.26", season="2025-2026"),
            self.match("other-competition", "13.09.26", competition="Coppa"),
            self.match("friendly", "12.09.26", friendly=True),
            self.match("sofa", "11.09.26", source="sofascore"),
        ]
        for match in invalid:
            self.appearance(self.young, match)
            self.lineup(match, "4-3-3")
        # A legacy appearance attached to a valid fixture is excluded as well.
        self.appearance(self.young, invalid[3], source="sofascore")
        self.db.commit()
        young = next(row for row in self.predict(
            official_only=True, competition="Serie A",
        ) if row["player_id"] == self.young.id)
        self.assertEqual(young["sample_size"], 5)
        history = self.history(official_only=True, competition="Serie A")
        self.assertEqual(history["sample_size"], 5)
        self.assertEqual(history["formation"], "3-5-2")
        self.assertEqual(history["cutoff_date_exclusive"], "2026-09-20")

    def test_fixture_opponent_membership_does_not_count_as_current_team(self):
        rival = self.player("Former Rival", "Inter", "forward")
        self.member(rival, "Rival", end=date(2026, 9, 19))
        self.member(rival, "Inter", start=date(2026, 9, 20))
        match = self.match("rival-match", "19.09.26")
        self.appearance(rival, match)
        self.db.commit()
        row = next(row for row in self.predict() if row["player_id"] == rival.id)
        self.assertEqual(row["sample_size"], 0)
        self.assertEqual(row["transfer_context"], "no_data")

    def test_confirmed_lineup_can_attribute_without_membership_and_reject_opponent(self):
        player = self.player("Listed Forward", "Inter", "forward", source="api_football")
        match = self.match("listed", "14.09.26")
        self.appearance(player, match, source="api_football")
        self.lineup(match, "3-5-2", players=[{"player": {"name": player.name}}])
        self.db.commit()
        row = next(row for row in self.predict() if row["player_id"] == player.id)
        self.assertEqual(row["sample_size"], 1)
        lineup = self.db.query(MatchTeamLineup).filter_by(match_id=match.id).one()
        lineup.team_name = "Rival"
        self.db.commit()
        rows = [row for row in self.predict() if row["player_id"] == player.id]
        self.assertTrue(all(row["sample_size"] == 0 for row in rows))

    def test_no_other_season_fill_even_if_same_team(self):
        old = self.player("Old Evidence", "Inter", "midfielder")
        self.member(old, "Inter", start=date(2025, 7, 1))
        match = self.match("old-season", "20.05.26", season="2025-2026")
        self.appearance(old, match)
        self.db.commit()
        row = next(row for row in self.predict() if row["player_id"] == old.id)
        self.assertEqual(row["sample_size"], 0)

    def test_api_and_diretta_identities_count_one_observation(self):
        alias = self.player("Forward Senior", "Inter", "forward", source="api_football")
        self.member(alias, "Inter")
        match = self.db.query(Match).filter_by(external_id="senior-0").one()
        self.appearance(alias, match, source="api_football")
        self.lineup(match, "3-1-4-2", source="diretta")
        self.db.commit()
        rows = [row for row in self.predict()
                if StarterPredictionService._same_person(row["player"], self.senior.name)]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sample_size"], 5)
        self.assertEqual(self.history()["sample_size"], 5)

    def test_formation_family_retains_observed_shape_and_explains_age(self):
        result = self.history()
        self.assertEqual(result["formation"], "3-5-2")
        self.assertEqual(result["history"][0]["observed_formation"], "3-1-4-2")
        self.assertTrue(result["history"][0]["family_mapping"])
        self.assertEqual(result["historical_agreement"], 100)
        self.assertEqual(result["confidence_kind"], "historical_agreement")
        self.assertEqual(result["evidence_age_days"], 1)
        self.assertEqual(result["coverage"], {
            "matches_with_formation": 5, "eligible_matches": 5,
        })
        self.assertEqual(FormationHistoryService.formation_family("3142"), "3-5-2")

    def test_youth_formation_and_wrong_fixture_are_not_senior_history(self):
        youth = self.match("youth", "19.09.26", home="Inter U20")
        self.lineup(youth, "4-3-3", team="Inter U20")
        self.lineup(youth, "4-3-3", team="Inter")  # Bad team label on youth fixture.
        self.db.commit()
        self.assertEqual(self.history()["formation"], "3-5-2")
        with self.assertRaises(ValueError):
            StarterPredictionService().predict(
                "Inter U20", season="2026-2027", target_external_match_id="target",
            )

    def test_future_completed_rows_are_excluded_without_target(self):
        tomorrow = date.today() + timedelta(days=1)
        match = self.match("future-completed", tomorrow.strftime("%d.%m.%y"))
        self.appearance(self.young, match)
        self.db.commit()
        result = StarterPredictionService().predict(
            "Inter", season="2026-2027", include_no_data=True,
        )
        young = next(row for row in result if row["player_id"] == self.young.id)
        self.assertEqual(young["sample_size"], 5)

    def test_recent_roles_use_same_competition_and_cutoff(self):
        items = [{"player": {"name": f"Role Player {index}"}} for index in range(11)]
        for lineup in self.db.query(MatchTeamLineup).all():
            lineup.formation = "3-5-2"
            lineup.raw_data = {"players": items}
        for day in (21, 22, 23, 24, 25):
            match = self.match(f"future-role-{day}", f"{day}.09.26", competition="Coppa")
            self.lineup(match, "4-3-3", players=items)
        self.db.commit()
        result = FormationHistoryService().recent_roles(
            "Inter", season="2026-2027", competition="Serie A",
            target_external_match_id="target",
        )
        self.assertEqual(result["0 player role"]["recent_tactical_position"], "goalkeeper")
        self.assertEqual(result["1 player role"]["recent_tactical_position"], "centre_back")
        self.assertEqual(result["1 player role"]["recent_tactical_sample"], 5)


    def test_all_youth_age_groups_and_reserves_are_separate_squads(self):
        from app.services.formation_history_service import same_squad
        for name in ("Inter U17", "Inter U18", "Inter Under 16", "Inter II",
                     "Inter Women", "Inter Primavera"):
            with self.subTest(name=name):
                self.assertFalse(same_squad("Inter", name))
                match = self.match("squad-" + name, "19.09.26", home=name)
                self.appearance(self.young, match)
                self.lineup(match, "4-3-3", team=name)
        self.assertTrue(same_squad("Inter", "Internazionale"))
        self.db.commit()
        row = next(row for row in self.predict() if row["player_id"] == self.young.id)
        self.assertEqual(row["sample_size"], 5)
        self.assertEqual(self.history()["sample_size"], 5)

    def test_repository_live_reads_retire_sofa_and_preserve_diretta_and_api(self):
        from app.database.repositories import AppearanceRepository
        from app.services.match_query_service import MatchQueryService
        match = self.db.query(Match).filter_by(external_id="senior-0").one()
        self.appearance(self.young, match, source="sofascore")
        self.appearance(self.senior, match, source="api_football")
        self.db.commit()
        stored_count = self.db.query(Appearance).count()
        for flags in ({}, {"all_teams": True}, {"historical_roster": True},
                      {"fixture_team_name": "Inter"}):
            with self.subTest(flags=flags):
                rows = AppearanceRepository(self.db).find("Inter", season="2026-2027", **flags)
                self.assertEqual({row[3].source for row in rows}, {"diretta", "api_football"})
        with patch("app.services.match_query_service.SessionLocal", self.sessions):
            rows = MatchQueryService().find("Inter", season="2026-2027")
        self.assertTrue(rows)
        self.assertTrue(all("sofascore" not in row["source"] for row in rows))
        self.assertEqual(self.db.query(Appearance).count(), stored_count)

    def test_retired_only_formation_history_is_explicitly_insufficient(self):
        for lineup in self.db.query(MatchTeamLineup).all():
            lineup.source = "sofascore"
        self.db.commit()
        history = self.history()
        self.assertIsNone(history["formation"])
        self.assertEqual(history["status"], "insufficient_data")
        self.assertEqual(history["confidence"], 0)
        self.assertEqual(history["forecast_confidence"], 0)
        self.assertEqual(history["sample_size"], 0)
        with patch(
            "app.services.probable_lineup_service.ProbableLineupService._prediction_candidates",
            return_value=[],
        ):
            for service in (ProbableLineupService(), RecentProbableLineupService()):
                result = service.select(
                    "Inter", season="2026-2027", target_external_match_id="target",
                )
                self.assertEqual(result["formation_status"], "insufficient_data")
                self.assertEqual(result["formation_forecast_confidence"], 0)
                self.assertTrue(result["formation_is_fallback"])
                self.assertEqual(result["formation_selection_reason"], "fallback_no_formation_history")
                self.assertEqual(result["starters"], [])

    def test_unproven_roster_fixture_does_not_create_an_observation(self):
        player = self.player("Unproven Forward", "Inter", "forward")
        match = self.match("unproven", "14.09.26")
        self.appearance(player, match)
        self.db.commit()
        result = StarterPredictionService().predict(
            "Inter", season="2026-2027", include_no_data=True,
        )
        row = next(row for row in result if row["player_id"] == player.id)
        self.assertEqual(row["sample_size"], 0)

    def test_duplicate_provider_fixtures_and_team_aliases_are_one_observation(self):
        match = self.match(
            "api-copy", "19.09.26", home="Internazionale", source="api_football",
        )
        self.appearance(self.senior, match, source="api_football")
        self.lineup(match, "3-1-4-2")
        self.db.commit()
        row = next(row for row in self.predict() if row["player_id"] == self.senior.id)
        self.assertEqual(row["sample_size"], 5)
        self.assertEqual(self.history()["sample_size"], 5)

    def test_legacy_analysis_pipeline_uses_verified_senior_eleven_and_explains_shape(self):
        roles = [
            ("goalkeeper", "goalkeeper"),
            ("centre_back", "defender"), ("centre_back", "defender"),
            ("centre_back", "defender"), ("right_wing_back", "midfielder"),
            ("central_midfield", "midfielder"), ("central_midfield", "midfielder"),
            ("central_midfield", "midfielder"), ("left_wing_back", "midfielder"),
            ("centre_forward", "forward"),
        ]
        matches = self.db.query(Match).filter(Match.status == "completed").all()
        starters = []
        profiles = []
        for index, (role, broad) in enumerate(roles):
            player = self.player(f"Senior Role {index}", "Inter", broad)
            self.member(player, "Inter")
            for match in matches:
                self.appearance(player, match)
            starters.append(player)
            profiles.append({
                "player_id": player.id, "primary_position": role,
                "positions": [role], "source": "manual",
            })
        starters.append(self.senior)
        for player in (self.senior, self.young):
            profiles.append({
                "player_id": player.id, "primary_position": "centre_forward",
                "positions": ["centre_forward"], "source": "manual",
            })
        for lineup in self.db.query(MatchTeamLineup).all():
            lineup.raw_data = {"players": [
                {"player": {"name": player.name}, "substitute": False}
                for player in starters
            ] + [{"player": {"name": self.young.name}, "substitute": True}]}
        self.db.commit()
        with ExitStack() as stack:
            base = "app.services.team_analysis_service."
            stack.enter_context(patch(base + "FixtureService.find", return_value=[{
                "external_match_id": "target", "source": "diretta",
                "home_team": "Inter", "away_team": "Rival",
                "kickoff_at": "2026-09-20T20:00:00+00:00",
            }]))
            stack.enter_context(patch(base + "ScheduleLoadService.analyze", return_value=None))
            stack.enter_context(patch(base + "PlayerInjuryService.find", return_value=[]))
            stack.enter_context(patch(base + "PlayerAvailabilityService.find", return_value=[]))
            stack.enter_context(patch(base + "DataQualityService.audit", return_value={
                "legacy_records": [], "possible_duplicate_groups": [],
            }))
            stack.enter_context(patch(
                "app.services.tactical_role_service.TacticalRoleService.find_for_players",
                return_value=profiles,
            ))
            result = TeamAnalysisService().analyze_legacy("Inter", season="2026-2027")
        self.assertEqual(result["algorithm_version"], TeamAnalysisService.ALGORITHM_VERSION)
        for key in ("lineup", "recent_lineup"):
            self.assertEqual(result[key]["formation"], "3-5-2")
            self.assertEqual(len(result[key]["starters"]), 11)
            self.assertFalse(result[key]["formation_is_fallback"])
            self.assertNotIn(self.young.id, {row["player_id"] for row in result[key]["starters"]})
        self.assertTrue(any("copertura 5/5" in alert for alert in result["alerts"]))

    def test_auto_lineup_preserves_observed_352_with_compatible_players(self):
        roles = [
            ("goalkeeper", "goalkeeper"),
            ("centre_back", "defender"), ("centre_back", "defender"),
            ("centre_back", "defender"), ("right_wing_back", "midfielder"),
            ("central_midfield", "midfielder"), ("central_midfield", "midfielder"),
            ("central_midfield", "midfielder"), ("left_wing_back", "midfielder"),
            ("centre_forward", "forward"), ("centre_forward", "forward"),
        ]
        candidates = [
            SelectionTests.player(index, role, position=broad)
            for index, (role, broad) in enumerate(roles)
        ]
        with patch(
            "app.services.probable_lineup_service.ProbableLineupService._prediction_candidates",
            return_value=candidates,
        ):
            result = ProbableLineupService().select(
                "Inter", season="2026-2027", target_external_match_id="target",
            )
        self.assertEqual(result["formation"], "3-5-2")
        self.assertEqual(len(result["starters"]), 11)
        self.assertFalse(result["formation_is_fallback"])
        self.assertEqual(result["formation_source"], "observed_history")



class SelectionTests(TestCase):
    @staticmethod
    def player(identity, role, probability=70, position="forward", **extra):
        return {
            "player_id": identity, "player": f"Player {identity}", "position": position,
            "tactical_position": role, "tactical_positions": [role] if role else [],
            "starter_probability": probability, "confidence": 70, "sample_size": 5,
            "current_team_sample_size": 5, "minutes_10": 80, "minutes_5": 80,
            "current_status": "active", **extra,
        }

    def test_natural_role_precedes_higher_probability_unverified_role(self):
        natural = self.player(1, "centre_forward", probability=55)
        unknown = self.player(2, None, probability=99)
        result = ProbableLineupService._select_candidates(
            [unknown, natural], "4-3-3", "minutes_10",
        )
        cf = next(row for row in result["starters"] if row["lineup_slot"] == "CF")
        self.assertEqual(cf["player_id"], 1)
        self.assertFalse(cf["role_fallback"])
        self.assertTrue(any(row["role_fallback"] for row in result["starters"]))

    def test_secondary_role_has_explicit_adaptation(self):
        secondary = self.player(
            1, "second_striker", tactical_positions=["second_striker", "right_winger"],
        )
        result = ProbableLineupService._select_candidates([secondary], "3-4-3", "minutes_5")
        self.assertEqual(result["starters"][0]["role_fit"], "declared_secondary_role")
        self.assertTrue(result["starters"][0]["role_fallback"])

    def test_unrelated_sample_cannot_fill_recent_lineup(self):
        row = self.player(
            1, "centre_forward", current_team_sample_size=0,
            appearances_5=5, transfer_context="previous_team_only",
        )
        result = ProbableLineupService._select_candidates([row], "3-5-2", "minutes_5")
        self.assertEqual(result["starters"], [])
        self.assertTrue(result["shortages"])

    def test_complete_historical_352_cannot_lose_to_probability_sum(self):
        initial = {
            "formation": "3-5-2", "starters": [
                self.player(index, "centre_forward", probability=60) for index in range(11)
            ], "shortages": {}, "formation_selection_reason": "observed_formation_history",
        }
        higher_probability_433 = {
            "formation": "4-3-3", "starters": [
                self.player(index, "centre_forward", probability=99) for index in range(11)
            ], "shortages": {},
        }
        select = Mock(return_value=higher_probability_433)
        result = TeamAnalysisService._choose_formation(
            initial, select, {"formation": "3-5-2", "history": [{"formation": "3-5-2"}]}, {},
        )
        self.assertEqual(result["formation"], "3-5-2")
        select.assert_not_called()

    def test_shortage_justifies_explained_formation_alternative(self):
        initial = {"formation": "3-5-2", "starters": [
            self.player(index, "centre_forward") for index in range(10)
        ]}
        def select(formation, **kwargs):
            return {"formation": formation, "starters": [
                self.player(index, "centre_forward") for index in range(11)
            ]}
        result = TeamAnalysisService._choose_formation(
            initial, select, {"formation": "3-5-2", "history": [{"formation": "3-5-2"}]}, {},
        )
        self.assertEqual(len(result["starters"]), 11)
        self.assertEqual(result["formation_selection_reason"], "historical_formation_shortages")

    def test_coverage_alert_distinguishes_historical_agreement_from_certainty(self):
        alerts = TeamAnalysisService._alerts(
            {"starters": [], "shortages": {}, "formation_analysis": {
                "coverage": {"matches_with_formation": 11, "eligible_matches": 20},
                "latest_observation_date": "2026-09-19", "evidence_age_days": 58,
            }}, [], [], {"legacy_records": [], "possible_duplicate_groups": []},
        )
        self.assertIn("11/20", alerts[0])
        self.assertIn("58 giorni", alerts[0])
        self.assertIn("non è certezza", alerts[0])


if __name__ == "__main__":
    main()

from app.services.player_injury_service import (
    PlayerInjuryService,
)
from app.services.probable_lineup_service import (
    ProbableLineupService,
)
from app.services.starter_prediction_service import (
    StarterPredictionService,
)
from app.services.data_quality_service import (
    DataQualityService,
)
from app.services.fixture_service import FixtureService


class TeamAnalysisService:

    def analyze(
        self,
        team_name,
        season=None,
        formation="4-3-3",
        competition_scope="club",
        official_only=False,
        friendlies_only=False,
        save_prediction=False,
    ):
        fixtures = FixtureService().find(
            team_name=team_name,
            season=season,
            competition_scope=competition_scope,
            limit=1,
        )
        target_match_id = (
            fixtures[0]["external_match_id"]
            if fixtures
            else None
        )
        lineup = ProbableLineupService().select(
            team_name=team_name,
            season=season,
            formation=formation,
            competition_scope=competition_scope,
            official_only=official_only,
            friendlies_only=friendlies_only,
            target_external_match_id=target_match_id,
        )
        predictions = StarterPredictionService().predict(
            team_name=team_name,
            season=season,
            competition_scope=competition_scope,
            official_only=official_only,
            friendlies_only=friendlies_only,
            include_no_data=True,
            target_external_match_id=target_match_id,
            save_snapshot=save_prediction,
        )
        active_injuries = PlayerInjuryService().find(
            team_name=team_name,
            active_only=True,
        )
        next_match_date = (
            fixtures[0]["kickoff_at"][:10]
            if (
                fixtures
                and fixtures[0]["kickoff_at"]
            )
            else None
        )
        for injury in active_injuries:
            injury["available_for_next_match"] = (
                bool(
                    next_match_date
                    and injury["end_date"]
                    and injury["end_date"]
                    < next_match_date
                )
            )
        data_quality = DataQualityService().audit(
            team_name,
            season,
        )
        starter_names = {
            row["player"]
            for row in lineup["starters"]
        }
        alternatives = [
            row
            for row in predictions
            if (
                row["player"] not in starter_names
                and row["current_status"] == "active"
            )
        ][:7]
        alerts = self._alerts(
            lineup,
            predictions,
            active_injuries,
            data_quality,
        )

        return {
            "team": team_name,
            "season": season,
            "lineup": lineup,
            "alternatives": alternatives,
            "active_injuries": active_injuries,
            "alerts": alerts,
            "players_analyzed": len(predictions),
            "data_quality": data_quality,
            "next_match": fixtures[0] if fixtures else None,
        }

    @staticmethod
    def _alerts(
        lineup,
        predictions,
        injuries,
        data_quality,
    ):
        alerts = []
        low_confidence = sum(
            row["confidence"] < 40
            for row in lineup["starters"]
        )
        no_sample = sum(
            row["sample_size"] == 0
            for row in predictions
        )

        if low_confidence:
            alerts.append(
                (
                    "1 titolare stimato con confidenza bassa."
                    if low_confidence == 1
                    else (
                        f"{low_confidence} titolari stimati "
                        "con confidenza bassa."
                    )
                )
            )
        if no_sample:
            alerts.append(
                (
                    "1 giocatore senza un campione utile "
                    "nel periodo."
                    if no_sample == 1
                    else (
                        f"{no_sample} giocatori senza un "
                        "campione utile nel periodo."
                    )
                )
            )
        if injuries:
            alerts.append(
                (
                    "1 infortunio attualmente aperto."
                    if len(injuries) == 1
                    else (
                        f"{len(injuries)} infortuni "
                        "attualmente aperti."
                    )
                )
            )
            expected_returns = sum(
                injury.get(
                    "available_for_next_match",
                    False,
                )
                for injury in injuries
            )
            if expected_returns:
                alerts.append(
                    (
                        "1 infortunato ha un rientro indicato "
                        "prima della prossima partita."
                        if expected_returns == 1
                        else (
                            f"{expected_returns} infortunati "
                            "hanno un rientro indicato prima "
                            "della prossima partita."
                        )
                    )
                )
        if lineup["shortages"]:
            alerts.append(
                "Rosa insufficiente per il modulo: "
                f'{lineup["shortages"]}.'
            )
        if data_quality["legacy_records"]:
            alerts.append(
                f'{len(data_quality["legacy_records"])} '
                "record legacy esclusi dall'analisi."
            )
        if data_quality["possible_duplicate_groups"]:
            alerts.append(
                f'{len(data_quality["possible_duplicate_groups"])} '
                "possibili duplicati segnalati dall'audit."
            )

        return alerts

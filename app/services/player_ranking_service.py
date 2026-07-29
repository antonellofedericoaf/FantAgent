from app.analysis.player_ranking import PlayerRankingEngine
from app.services.player_summary_service import (
    PlayerSummaryService,
)


class PlayerRankingService:

    def __init__(self):
        self.summary_service = PlayerSummaryService()
        self.engine = PlayerRankingEngine()

    def rank(
        self,
        team_name: str,
        season=None,
        player_name=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        from_date=None,
        to_date=None,
        position=None,
        min_appearances=0,
        injury_status="all",
        availability_status=None,
        limit=None,
    ):
        requested_status = (
            availability_status or injury_status
        )
        summaries = self.summary_service.summarize(
            team_name=team_name,
            season=season,
            player_name=player_name,
            friendlies_only=friendlies_only,
            official_only=official_only,
            competition_scope=competition_scope,
            from_date=from_date,
            to_date=to_date,
        )
        rankings = [
            self.engine.calculate(summary)
            for summary in summaries
            if (
                summary["appearances"]
                >= min_appearances
                and (
                    position is None
                    or summary["position"] == position
                )
                and (
                    requested_status == "all"
                    or summary["current_status"]
                    == requested_status
                )
            )
        ]
        rankings.sort(
            key=lambda item: (
                item["ranking_score"],
                item["confidence"],
                item["minutes"],
                item["player"],
            ),
            reverse=True,
        )

        return (
            rankings[:limit]
            if limit
            else rankings
        )

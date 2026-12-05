from app.services.api_football_availability_service import ApiFootballAvailabilityService


class PlayerInjuryService:
    def find(self, team_name, player_name=None, active_only=False):
        rows = ApiFootballAvailabilityService().load(team_name)["history"]
        if player_name:
            rows = [r for r in rows if player_name.casefold() in r["player"].casefold()]
        return [r for r in rows if r["active"] or not active_only]

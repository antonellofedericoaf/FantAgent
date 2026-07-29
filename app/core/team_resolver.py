class TeamResolver:

    TEAMS = {

        "diretta": {

            "napoli": "https://www.diretta.it/squadra/napoli/69Dxbc61/",

        }

    }


    def get_team_url(self, source: str, team: str):

        source_data = self.TEAMS.get(source)

        if not source_data:
            return None

        return source_data.get(
            team.lower()
        )
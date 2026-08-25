from app.services.fantacalcio_squad_service_v9 import (
    FantacalcioStrategicSquadService as StrategicV9,
)


class FantacalcioStrategicSquadService(StrategicV9):
    MODEL_VERSION = "fantacalcio_squad_v3.7"

    @staticmethod
    def _league_factor(competition, team):
        value = f"{competition} {team}".casefold()
        if any(token in value for token in ("u19", "u20", "u21", "u23", "primavera", "youth")):
            return 0.6
        if any(token in value for token in (
            "serie b", "2. bundesliga", "segunda división", "segunda division",
            "ligue 2", "league one", "league two", "segunda liga",
        )):
            return 0.8
        if "premier league" in value and "women" not in value:
            return 1.1
        if any(token in value for token in (
            "eredivisie", "pro league", "first division a", "süper lig",
            "super lig", "primeira liga", "liga portugal", "championship",
        )):
            return 0.9
        if any(token in value for token in (
            "serie a", "bundesliga", "laliga", "la liga", "ligue 1",
        )):
            return 1.0
        return 0.7

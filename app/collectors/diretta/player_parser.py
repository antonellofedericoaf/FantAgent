import json

from bs4 import BeautifulSoup

from app.models.player_data import (
    PlayerCareerStat,
    PlayerMatchData,
)
from app.normalization.season import (
    classify_competition,
    classify_competition_scope,
    normalize_football_season,
)


class PlayerParser:

    MATCH_STAT_FIELDS = {
        "541": "assists",
        "595": "minutes",
        "596": "goals",
        "599": "yellow_cards",
        "600": "red_cards",
        "649": "saves",
        "965": "shots_faced",
    }

    MATCH_STAT_TYPES = {
        "minutes-played": "minutes",
        "goal": "goals",
        "goals": "goals",
        "assist": "assists",
        "assists": "assists",
        "yellow-card": "yellow_cards",
        "red-card": "red_cards",
        "saves": "saves",
        "saves-shots": "shots_faced",
    }

    STAT_FIELDS = {
        "Rating": ("rating", float),
        "Partite Giocate": ("appearances", int),
        "Percentuale Parate": ("save_percentage", float),
        "Shutout": ("clean_sheets", int),
        "Gol": ("goals", int),
        "Gol Fatti": ("goals", int),
        "Assist": ("assists", int),
        "Cartellini Gialli": ("yellow_cards", int),
        "Cartellini Rossi": ("red_cards", int),
    }

    def parse(self, html, title, player):

        soup = BeautifulSoup(
            html,
            "html.parser"
        )

        player.career_stats = self.parse_career_stats(
            soup
        )

        player.matches = self.parse_last_matches(
            html
        )

        return player

    def parse_last_matches(self, html):

        marker = '"lastMatchesData":'
        marker_index = html.find(marker)

        if marker_index == -1:
            return []

        json_start = marker_index + len(marker)

        try:
            payload, _ = json.JSONDecoder().raw_decode(
                html[json_start:]
            )
        except json.JSONDecodeError:
            return []

        return self.parse_last_matches_payload(
            payload
        )

    def parse_last_matches_payload(self, payload):

        return [
            self._parse_match(match)
            for match in payload.get(
                "lastMatches",
                []
            )
        ]

    def _parse_match(self, match):

        raw_stats = match.get("stats")
        parsed_stats = {}

        if isinstance(raw_stats, dict):

            for stat_id, stat in raw_stats.items():

                field_name = (
                    self.MATCH_STAT_FIELDS.get(stat_id)
                    or self.MATCH_STAT_TYPES.get(
                        stat.get("type")
                    )
                )

                if not field_name:
                    continue

                parsed_stats[field_name] = (
                    self._optional_int(
                        stat.get("value")
                    )
                )

        absence_status = (
            match.get("absenceCategory") or None
        )

        match_id = match["eventEncodedId"]
        match_date = match.get(
            "eventStartTime",
            ""
        )
        source_season = match.get(
            "tournamentSeason",
            ""
        )
        competition_type = classify_competition(
            match.get("tournamentTemplateShortCode"),
            match.get("tournamentTitle"),
        )
        competition_scope = classify_competition_scope(
            match.get("tournamentTemplateShortCode"),
            match.get("tournamentTitle"),
        )
        football_season = normalize_football_season(
            source_season,
            match_date,
            competition_type,
        )

        return PlayerMatchData(
            external_match_id=match_id,
            date=match_date,
            competition=match.get(
                "tournamentTitle",
                ""
            ),
            source_season=source_season,
            football_season=football_season,
            competition_type=competition_type,
            competition_scope=competition_scope,
            is_friendly=(
                competition_type == "friendly"
            ),
            home_team=match.get(
                "homeParticipantName",
                ""
            ),
            away_team=match.get(
                "awayParticipantName",
                ""
            ),
            home_score=match.get("homeScore"),
            away_score=match.get("awayScore"),
            rating=self._optional_float(
                match.get("rating")
            ),
            played=(
                parsed_stats.get("minutes")
                is not None
            ),
            starter=None,
            on_bench=absence_status == "in panchina",
            absence_status=absence_status,
            source="diretta",
            match_url=(
                "https://www.diretta.it/partita/"
                f"?mid={match_id}"
            ),
            raw_stats=raw_stats if isinstance(
                raw_stats,
                dict
            ) else {},
            **parsed_stats,
        )

    @staticmethod
    def _optional_int(value):

        if value is None:
            return None

        normalized = str(value).strip().rstrip("'")

        if normalized in {"", "-", "–"}:
            return None

        try:
            return int(normalized)
        except ValueError:
            return None

    @staticmethod
    def _optional_float(value):

        if value is None:
            return None

        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def parse_career_stats(self, soup):

        results = []

        for table in soup.select(".careerTab"):

            header = table.select_one(
                ".careerTab__row--main"
            )

            if not header:
                continue

            stat_definitions = [
                self.STAT_FIELDS.get(cell.get("title"))
                for cell in header.select(
                    ".careerTab__stat"
                )
            ]

            for row in table.select(
                ".careerTab__row"
            ):

                classes = row.get("class", [])

                if (
                    "careerTab__row--main" in classes
                    or "careerTab__row--total" in classes
                ):
                    continue

                season = row.select_one(
                    ".careerTab__season"
                )
                team = row.select_one(
                    ".careerTab__participant [title]"
                )
                competition = row.select_one(
                    ".careerTab__competition a[title]"
                )

                if not all(
                    (season, team, competition)
                ):
                    continue

                values = {
                    "season": season.get_text(
                        " ",
                        strip=True
                    ),
                    "team": team.get("title"),
                    "competition": competition.get(
                        "title"
                    ),
                }

                stat_cells = row.select(
                    ".careerTab__stat"
                )

                for definition, cell in zip(
                    stat_definitions,
                    stat_cells
                ):

                    if not definition:
                        continue

                    field_name, converter = definition
                    raw_value = cell.get_text(
                        " ",
                        strip=True
                    )

                    try:
                        values[field_name] = converter(
                            raw_value
                        )
                    except (TypeError, ValueError):
                        values[field_name] = None

                results.append(
                    PlayerCareerStat(**values)
                )

        return results

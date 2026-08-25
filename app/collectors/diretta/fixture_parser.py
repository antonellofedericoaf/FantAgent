import re
from datetime import datetime
from zoneinfo import ZoneInfo

from app.models.player_data import FixtureData
from app.normalization.season import (
    classify_competition,
    classify_competition_scope,
    football_season_from_date,
)


class FixtureParser:

    FEED_PATTERN = re.compile(
        r'cjs\.initialFeeds\["summary-fixtures"\]'
        r"\s*=\s*\{\s*data:\s*`(.*?)`",
        re.DOTALL,
    )
    RESULTS_FEED_PATTERN = re.compile(
        r'cjs\.initialFeeds\["summary-results"\]'
        r"\s*=\s*\{\s*data:\s*`(.*?)`",
        re.DOTALL,
    )

    def parse(self, html):
        match = self.FEED_PATTERN.search(html)
        if not match:
            return []

        feed = self._repair_encoding(match.group(1))
        competition = {}
        fixtures = []

        for segment in feed.split("~"):
            fields = self._fields(segment)
            if "ZA" in fields:
                competition = {
                    "title": fields.get("ZK", ""),
                    "short_code": fields.get("ZAC"),
                }
                continue
            if "AA" not in fields or "AD" not in fields:
                continue

            try:
                kickoff = datetime.fromtimestamp(
                    int(fields["AD"]),
                    tz=ZoneInfo("UTC"),
                ).astimezone(ZoneInfo("Europe/Rome"))
            except (TypeError, ValueError, OverflowError):
                continue

            competition_type = classify_competition(
                competition.get("short_code"),
                competition.get("title"),
            )
            fixtures.append(FixtureData(
                external_match_id=fields["AA"],
                date=kickoff.strftime("%d.%m.%y"),
                kickoff_at=kickoff.isoformat(),
                competition=competition.get("title", ""),
                football_season=football_season_from_date(
                    kickoff.date()
                ),
                competition_type=competition_type,
                competition_scope=classify_competition_scope(
                    competition.get("short_code"),
                    competition.get("title"),
                ),
                home_team=fields.get("AE", ""),
                away_team=fields.get("AF", ""),
                is_friendly=competition_type == "friendly",
                match_url=(
                    "https://www.diretta.it/partita/"
                    f"?mid={fields['AA']}"
                ),
            ))

        return fixtures

    def parse_result_ids(self, html):
        match = self.RESULTS_FEED_PATTERN.search(html)
        if not match:
            return []
        feed = self._repair_encoding(match.group(1))
        return list(dict.fromkeys(
            fields["AA"] for segment in feed.split("~")
            if (fields := self._fields(segment)).get("AA")
        ))

    def parse_results(self, html):
        match = self.RESULTS_FEED_PATTERN.search(html)
        if not match:
            return []
        feed = self._repair_encoding(match.group(1))
        competition = {}
        results = []

        for segment in feed.split("~"):
            fields = self._fields(segment)
            if "ZA" in fields:
                competition = {
                    "title": fields.get("ZK", ""),
                    "short_code": fields.get("ZAC"),
                }
                continue
            if "AA" not in fields or "AD" not in fields:
                continue

            try:
                kickoff = datetime.fromtimestamp(
                    int(fields["AD"]),
                    tz=ZoneInfo("UTC"),
                ).astimezone(ZoneInfo("Europe/Rome"))
                home_score = int(fields["AG"])
                away_score = int(fields["AH"])
            except (KeyError, TypeError, ValueError, OverflowError):
                continue

            competition_type = classify_competition(
                competition.get("short_code"),
                competition.get("title"),
            )
            results.append(FixtureData(
                external_match_id=fields["AA"],
                date=kickoff.strftime("%d.%m.%y"),
                kickoff_at=kickoff.isoformat(),
                competition=competition.get("title", ""),
                football_season=football_season_from_date(
                    kickoff.date()
                ),
                competition_type=competition_type,
                competition_scope=classify_competition_scope(
                    competition.get("short_code"),
                    competition.get("title"),
                ),
                home_team=fields.get("AE", ""),
                away_team=fields.get("AF", ""),
                is_friendly=competition_type == "friendly",
                status="completed",
                home_score=home_score,
                away_score=away_score,
                match_url=(
                    "https://www.diretta.it/partita/"
                    f"?mid={fields['AA']}"
                ),
            ))

        return results

    @staticmethod
    def _fields(segment):
        result = {}
        for item in segment.split("¬"):
            if "÷" not in item:
                continue
            key, value = item.split("÷", 1)
            result[key] = value
        return result

    @staticmethod
    def _repair_encoding(value):
        if "Ã·" not in value and "Â¬" not in value:
            return value
        try:
            return value.encode("latin1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return (
                value.replace("Ã·", "÷")
                .replace("Â¬", "¬")
            )

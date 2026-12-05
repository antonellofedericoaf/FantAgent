import re
from datetime import date

from app.core.browser import BrowserManager
from app.normalization.season import (
    parse_diretta_date,
)

from app.collectors.diretta.player_parser import PlayerParser
from app.collectors.diretta.injury_parser import (
    InjuryHistoryParser,
)
from app.collectors.diretta.match_event_parser import (
    MatchEventParser,
)


class PlayerCollector:

    BASE_URL = "https://www.diretta.it"
    MAX_MATCH_PAGES = 100

    def __init__(self):

        self.browser = BrowserManager()

        self.parser = PlayerParser()
        self.injury_parser = InjuryHistoryParser()
        self.match_event_parser = MatchEventParser()
        self._event_payload_cache = {}

    def start(self):
        self.browser.start()
        return self

    def close(self):
        self.browser.close()

    def collect(
        self,
        player,
        season=None,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        from_date=None,
        to_date=None,
        collect_injuries=False,
        injury_from_date=None,
        injury_to_date=None,
        collect_matches=True,
        target_match_ids=None,
    ):

        manages_browser = self.browser.page is None

        if manages_browser:
            self.start()

        try:

            if not collect_matches:
                if collect_injuries:
                    self._collect_injuries(
                        player,
                        from_date=injury_from_date,
                        to_date=injury_to_date,
                    )
                return player

            result = self._collect_initial_page(
                player
            )

            if not self._can_skip_pagination(
                result.matches,
                from_date=from_date,
            ):
                self.browser.goto(
                    self.BASE_URL + player.profile_url
                )

                result = self.parser.parse(
                    self.browser.html(),
                    self.browser.title(),
                    player,
                )

                self._collect_more_matches(
                    result,
                    season=season,
                    from_date=from_date,
                )

            if season:
                result.matches = [
                    match
                    for match in result.matches
                    if match.season == season
                ]

            result.matches = [
                match
                for match in result.matches
                if self._matches_filters(
                    match,
                    friendlies_only=friendlies_only,
                    official_only=official_only,
                    competition_scope=competition_scope,
                    from_date=from_date,
                    to_date=to_date,
                )
            ]

            if target_match_ids is not None:
                result.matches = [m for m in result.matches if m.external_match_id in target_match_ids]
            self._enrich_match_events(result)

            if collect_injuries:
                self._collect_injuries(
                    result,
                    from_date=injury_from_date,
                    to_date=injury_to_date,
                )

            return result

        finally:

            if manages_browser:
                self.close()

    def _collect_initial_page(self, player):

        url = self.BASE_URL + player.profile_url

        try:
            response = self.browser.page.request.get(
                url,
                timeout=30000,
            )

            if response.ok:
                return self.parser.parse(
                    response.text(),
                    "",
                    player,
                )
        except Exception:
            pass

        self.browser.goto(url)

        return self.parser.parse(
            self.browser.html(),
            self.browser.title(),
            player,
        )

    @staticmethod
    def _can_skip_pagination(
        matches,
        from_date=None,
    ):
        if not from_date:
            return False

        start = PlayerCollector._parse_iso_date(
            from_date
        )
        parsed_dates = [
            parsed
            for match in matches
            if (
                parsed := parse_diretta_date(
                    match.date
                )
            )
        ]

        if not parsed_dates:
            return True

        return min(parsed_dates) <= start

    def _collect_more_matches(
        self,
        player,
        season=None,
        from_date=None,
    ):

        page = self.browser.page
        matches_by_id = {
            match.external_match_id: match
            for match in player.matches
            if (
                season is None
                or match.season == season
            )
        }
        season_found = bool(matches_by_id)

        for _ in range(self.MAX_MATCH_PAGES):

            load_more = page.get_by_text(
                re.compile(
                    r"^\s*MOSTRA\s+PI[ÙU]\s+INCONTRI\s*$",
                    re.IGNORECASE,
                )
            ).first

            if not load_more.count():
                break

            try:
                with page.expect_response(
                    lambda response: (
                        "/feed/plm_" in response.url
                    ),
                    timeout=15000,
                ) as response_info:
                    load_more.click(
                        timeout=10000,
                        force=True,
                    )

                payload = response_info.value.json()

            except Exception:
                break

            new_matches = (
                self.parser.parse_last_matches_payload(
                    payload
                )
            )

            selected_matches = [
                match
                for match in new_matches
                if (
                    season is None
                    or match.season == season
                )
            ]

            for match in selected_matches:
                matches_by_id[
                    match.external_match_id
                ] = match

            if selected_matches:
                season_found = True
            elif season and season_found:
                break

            if self._reached_date_boundary(
                new_matches,
                from_date,
            ):
                break

            if not payload.get(
                "hasMoreLastMatches",
                False,
            ):
                break

            page.wait_for_timeout(500)

        player.matches = list(
            matches_by_id.values()
        )

    @staticmethod
    def _reached_date_boundary(
        matches,
        from_date,
    ):
        if not from_date:
            return False
        start = PlayerCollector._parse_iso_date(
            from_date
        )
        dates = [
            parsed
            for match in matches
            if (
                parsed := parse_diretta_date(
                    match.date
                )
            )
        ]
        return bool(dates and min(dates) <= start)

    @staticmethod
    def _matches_filters(
        match,
        friendlies_only=False,
        official_only=False,
        competition_scope="club",
        from_date=None,
        to_date=None,
    ):

        if friendlies_only and not match.is_friendly:
            return False

        if official_only and match.is_friendly:
            return False

        if (
            competition_scope != "all"
            and match.competition_scope
            != competition_scope
        ):
            return False

        match_date = parse_diretta_date(
            match.date
        )

        if not match_date:
            return not (from_date or to_date)

        start = PlayerCollector._parse_iso_date(
            from_date
        )
        end = PlayerCollector._parse_iso_date(
            to_date
        )

        if start and match_date < start:
            return False

        if end and match_date > end:
            return False

        return True

    @staticmethod
    def _parse_iso_date(value):

        if value is None or isinstance(value, date):
            return value

        return date.fromisoformat(value)

    def _enrich_match_events(self, player):

        for match in player.matches:
            match_id = match.external_match_id
            payload = self._event_payload_cache.get(
                match_id
            )

            if payload is not None:
                self.match_event_parser.enrich_match(
                    match,
                    player.external_id,
                    payload,
                )
                continue

            url = (
                "https://400.flashscore.ninja/"
                "400/x/feed/df_sui_1_"
                f"{match_id}"
            )

            try:
                response = self.browser.page.request.get(
                    url,
                    headers={
                        "x-fsign": "SW9D1eZo",
                    },
                    timeout=15000,
                )

                if not response.ok:
                    continue

                payload = response.text()
                self._event_payload_cache[
                    match_id
                ] = payload

                self.match_event_parser.enrich_match(
                    match,
                    player.external_id,
                    payload,
                )
            except Exception:
                continue

    def _collect_injuries(
        self,
        player,
        from_date=None,
        to_date=None,
    ):
        url = (
            self.BASE_URL
            + player.profile_url.rstrip("/")
            + "/storico-infortuni/"
        )

        try:
            response = self.browser.page.request.get(
                url,
                timeout=30000,
            )
            if response.ok:
                player.injuries = self.injury_parser.filter_period(
                    self.injury_parser.parse(response.text()),
                    from_date=from_date,
                    to_date=to_date,
                )
                return
        except Exception:
            pass

        self.browser.goto(url)
        player.injuries = self.injury_parser.filter_period(
            self.injury_parser.parse(self.browser.html()),
            from_date=from_date,
            to_date=to_date,
        )

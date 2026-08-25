from datetime import date, datetime

from bs4 import BeautifulSoup

from app.models.player_data import PlayerInjuryData


class InjuryHistoryParser:

    def parse(self, html):
        soup = BeautifulSoup(html, "html.parser")
        injuries = []

        for row in soup.select(
            ".injuryTable__row:not(.injuryTable__row--main)"
        ):
            dates = row.select(".injuryTable__date")
            injury = row.select_one(".injuryTable__typeInfo")

            if len(dates) < 2 or injury is None:
                continue

            start_date = self._date(
                dates[0].get_text(" ", strip=True)
            )
            end_date = self._date(
                dates[1].get_text(" ", strip=True)
            )

            if start_date is None:
                continue

            injuries.append(PlayerInjuryData(
                start_date=start_date,
                end_date=end_date,
                injury_type=injury.get_text(
                    " ",
                    strip=True,
                ),
            ))

        return injuries

    @staticmethod
    def filter_period(
        injuries,
        from_date=None,
        to_date=None,
    ):
        period_start = InjuryHistoryParser._as_date(from_date)
        period_end = InjuryHistoryParser._as_date(to_date)

        def overlaps(injury):
            injury_start = InjuryHistoryParser._as_date(
                injury.start_date
            )
            injury_end = InjuryHistoryParser._as_date(
                injury.end_date
            )
            if injury_start is None:
                return False
            return (
                (period_end is None or injury_start <= period_end)
                and (
                    period_start is None
                    or injury_end is None
                    or injury_end >= period_start
                )
            )

        return [
            injury for injury in injuries
            if overlaps(injury)
        ]

    @staticmethod
    def _as_date(value):
        if value is None or isinstance(value, date):
            return value
        try:
            return date.fromisoformat(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _date(value):
        value = value.strip()
        if not value or value in {"-", "–"}:
            return None

        try:
            return datetime.strptime(
                value,
                "%d.%m.%Y",
            ).date().isoformat()
        except ValueError:
            return None

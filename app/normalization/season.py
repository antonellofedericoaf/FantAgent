from datetime import date, datetime


FRIENDLY_CODES = {"CF"}
NATIONAL_COMPETITION_CODES = {
    "ACN",
    "CA",
    "EC",
    "FI",
    "GC",
    "UNL",
    "WC",
}
NATIONAL_COMPETITION_TERMS = (
    "amichevoli internazionali",
    "coppa d'africa",
    "coppa d'asia",
    "copa america",
    "europei",
    "mondiali",
    "nations league",
    "qualificazioni",
)


def parse_diretta_date(value: str) -> date | None:

    try:
        return datetime.strptime(
            value,
            "%d.%m.%y",
        ).date()
    except (TypeError, ValueError):
        return None


def classify_competition(
    short_code: str | None,
    title: str | None,
) -> str:

    normalized_title = (title or "").lower()

    if (
        short_code in FRIENDLY_CODES
        or "amichevol" in normalized_title
        or "friendly" in normalized_title
    ):
        return "friendly"

    return "official"


def normalize_football_season(
    source_season: str | None,
    match_date: str,
    competition_type: str,
) -> str:

    normalized_source = (
        (source_season or "")
        .replace("/", "-")
        .strip()
    )

    if (
        competition_type != "friendly"
        and normalized_source
    ):
        return normalized_source

    parsed_date = parse_diretta_date(match_date)

    if not parsed_date:
        return normalized_source

    return football_season_from_date(parsed_date)


def football_season_from_date(parsed_date: date) -> str:
    if parsed_date.month >= 7:
        start_year = parsed_date.year
    else:
        start_year = parsed_date.year - 1

    return f"{start_year}-{start_year + 1}"


def football_season_date_range(season: str):
    normalized = (season or "").replace("/", "-")
    parts = normalized.split("-")
    if (
        len(parts) != 2
        or not all(part.isdigit() for part in parts)
    ):
        raise ValueError(f"Stagione non valida: {season}")
    start_year, end_year = map(int, parts)
    if end_year != start_year + 1:
        raise ValueError(f"Stagione non valida: {season}")
    return (
        f"{start_year:04d}-07-01",
        f"{end_year:04d}-06-30",
    )


def classify_competition_scope(
    short_code: str | None,
    title: str | None,
) -> str:
    normalized_title = (title or "").lower()

    if (
        short_code in NATIONAL_COMPETITION_CODES
        or any(
            term in normalized_title
            for term in NATIONAL_COMPETITION_TERMS
        )
    ):
        return "national"

    return "club"

from dataclasses import dataclass
from time import sleep

import requests
from sqlalchemy import DateTime, cast

from app.collectors.diretta.match_event_parser import (
    MatchEventParser,
)
from app.normalization.team_names import same_team
from app.database.repositories import PlayerRepository
from app.models.player_data import PlayerData
from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    Match,
    Player,
    PlayerExternalIdentity,
    Team,
)

class LineupUnavailableError(ValueError):
    pass

@dataclass(frozen=True)
class DirettaLineupPlayer:
    external_id: str
    name: str
    profile_url: str | None
    team_side: int | None
    starter: bool


class DirettaLineupParser:

    RECORD_SEPARATOR = "¬~"
    FIELD_SEPARATOR = "¬"
    VALUE_SEPARATOR = "÷"

    def parse(self, payload):
        section = None
        team_side = None
        players = []

        for record in (payload or "").split(
            self.RECORD_SEPARATOR
        ):
            fields = self._fields(record)
            if not fields:
                continue

            if "LB" in fields:
                label = fields["LB"].casefold()
                if "formazioni iniziali" in label:
                    section = "starting"
                elif "panchina" in label:
                    section = "bench"
                else:
                    section = None

            if "LC" in fields:
                try:
                    team_side = int(fields["LC"])
                except (TypeError, ValueError):
                    team_side = None

            external_id = fields.get("LP")
            name = fields.get("LI")
            if (
                section not in {"starting", "bench"}
                or not external_id
                or not name
            ):
                continue

            players.append(DirettaLineupPlayer(
                external_id=external_id,
                name=name,
                profile_url=fields.get("NU"),
                team_side=team_side,
                starter=section == "starting",
            ))

        return players

    def _fields(self, record):
        result = {}
        for field in record.split(self.FIELD_SEPARATOR):
            if self.VALUE_SEPARATOR not in field:
                continue
            key, value = field.split(
                self.VALUE_SEPARATOR, 1
            )
            result[key] = value
        return result


class DirettaLineupService:

    BASE_URL = (
        "https://400.flashscore.ninja/"
        "400/x/feed/df_li_1_"
    )
    HEADERS = {"x-fsign": "SW9D1eZo"}
    EVENT_BASE_URL = (
        "https://400.flashscore.ninja/"
        "400/x/feed/df_sui_1_"
    )

    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.parser = DirettaLineupParser()
        self.event_parser = MatchEventParser()

    def fetch(self, external_match_id, retries=3):
        last_error = None
        for attempt in range(retries):
            try:
                response = self.session.get(
                    self.BASE_URL + external_match_id,
                    headers=self.HEADERS,
                    timeout=20,
                )
                response.raise_for_status()
                players = self.parser.parse(response.text)
                starters = [
                    player for player in players
                    if player.starter
                ]
                if len(starters) < 11:
                    raise LineupUnavailableError(
                        "Formazione iniziale incompleta "
                        f"({len(starters)} titolari)."
                    )
                return players
            except Exception as error:
                last_error = error
                if attempt + 1 < retries:
                    sleep(0.4 * (attempt + 1))
        raise last_error

    def fetch_events(self, external_match_id):
        response = self.session.get(
            self.EVENT_BASE_URL + external_match_id,
            headers=self.HEADERS,
            timeout=20,
        )
        response.raise_for_status()
        return response.text

    def reconcile_matches(self, external_match_ids, team_name=None):
        match_ids = list(dict.fromkeys(
            match_id for match_id in external_match_ids
            if match_id
        ))
        result = {
            "matches_requested": len(match_ids),
            "matches_reconciled": 0,
            "starters_created": 0,
            "starters_corrected": 0,
            "bench_corrected": 0,
            "players_created": 0,
            "lineups_unavailable": [],
            "unmatched_players": [],
            "errors": [],
        }
        if not match_ids:
            return result

        db = SessionLocal()
        try:
            matches = (
                db.query(Match)
                .filter(
                    Match.external_source == "diretta",
                    Match.external_id.in_(match_ids),
                )
                .all()
            )
            for match in matches:
                try:
                    lineup = self.fetch(match.external_id)
                    try:
                        event_payload = self.fetch_events(
                            match.external_id
                        )
                    except requests.RequestException:
                        event_payload = None
                    counts = self._reconcile_match(
                        db, match, lineup, team_name,
                        event_payload,
                    )
                    for key, value in counts.items():
                        if key == "unmatched_players":
                            result[key].extend(value)
                        else:
                            result[key] += value
                    result["matches_reconciled"] += 1
                    db.commit()
                except LineupUnavailableError as error:
                    db.rollback()
                    result["lineups_unavailable"].append({
                        "external_match_id": match.external_id,
                        "match": (
                            f"{match.home_team} - "
                            f"{match.away_team}"
                        ),
                        "reason": str(error),
                    })
                except Exception as error:
                    db.rollback()
                    result["errors"].append({
                        "external_match_id": match.external_id,
                        "match": (
                            f"{match.home_team} - "
                            f"{match.away_team}"
                        ),
                        "error": str(error),
                    })
            return result
        finally:
            db.close()

    def reconcile_season(
        self,
        season,
        from_date=None,
        team_name=None,
    ):
        db = SessionLocal()
        try:
            query = (
                db.query(Match)
                .filter(
                    Match.external_source == "diretta",
                    Match.status == "completed",
                    Match.football_season == season,
                )
            )
            if from_date:
                query = query.filter(
                    cast(
                        Match.kickoff_at, DateTime(timezone=True)
                    ) >= from_date
                )
            matches = query.all()
            if team_name:
                matches = [
                    match for match in matches
                    if same_team(match.home_team, team_name)
                    or same_team(match.away_team, team_name)
                ]
            match_ids = [match.external_id for match in matches]
        finally:
            db.close()
        return self.reconcile_matches(
            match_ids, team_name=team_name
        )

    def _reconcile_match(
        self, db, match, lineup, team_name=None,
        event_payload=None,
    ):
        if team_name:
            team_side = self._team_side(match, team_name)
            lineup = [
                player for player in lineup
                if player.team_side == team_side
            ]
        external_ids = {
            player.external_id for player in lineup
        }
        direct = (
            db.query(Player)
            .filter(
                Player.external_source == "diretta",
                Player.external_id.in_(external_ids),
            )
            .all()
        )
        players_by_external = {
            player.external_id: player for player in direct
        }

        missing_ids = external_ids - set(players_by_external)
        if missing_ids:
            identities = (
                db.query(PlayerExternalIdentity, Player)
                .join(
                    Player,
                    Player.id
                    == PlayerExternalIdentity.player_id,
                )
                .filter(
                    PlayerExternalIdentity.source == "diretta",
                    PlayerExternalIdentity.external_id.in_(missing_ids),
                )
                .all()
            )
            for identity, player in identities:
                players_by_external[
                    identity.external_id
                ] = player

        existing = {
            appearance.player_id: appearance
            for appearance in (
                db.query(Appearance)
                .filter(
                    Appearance.match_id == match.id,
                    Appearance.source == "diretta",
                )
                .all()
            )
        }
        counts = {
            "starters_created": 0,
            "starters_corrected": 0,
            "bench_corrected": 0,
            "players_created": 0,
            "unmatched_players": [],
        }

        for lineup_player in lineup:
            player = players_by_external.get(
                lineup_player.external_id
            )
            if (
                player is None
                and team_name
                and lineup_player.starter
            ):
                player = self._create_player(
                    db, lineup_player, team_name
                )
                if player is not None:
                    players_by_external[
                        lineup_player.external_id
                    ] = player
                    counts["players_created"] += 1
            if player is None:
                if lineup_player.starter:
                    counts["unmatched_players"].append({
                        "external_match_id": match.external_id,
                        "player": lineup_player.name,
                        "external_id": (
                            lineup_player.external_id
                        ),
                    })
                continue

            appearance = existing.get(player.id)
            substituted_in, substituted_out = (
                self.event_parser.player_substitutions(
                    event_payload or "",
                    lineup_player.external_id,
                )
            )
            if lineup_player.starter:
                if appearance is None:
                    appearance = Appearance(
                        match_id=match.id,
                        player_id=player.id,
                        source="diretta",
                        played=True,
                        starter=True,
                        on_bench=False,
                    )
                    db.add(appearance)
                    existing[player.id] = appearance
                    counts["starters_created"] += 1
                else:
                    changed = (
                        appearance.starter is not True
                        or appearance.played is not True
                        or appearance.on_bench is True
                    )
                    appearance.played = True
                    appearance.starter = True
                    appearance.on_bench = False
                    if changed:
                        counts["starters_corrected"] += 1
                appearance.substituted_out_minute = substituted_out
                appearance.minutes = substituted_out or 90
            elif substituted_in is not None:
                if appearance is None:
                    appearance = Appearance(
                        match_id=match.id,
                        player_id=player.id,
                        source="diretta",
                    )
                    db.add(appearance)
                    existing[player.id] = appearance
                changed = (
                    appearance.played is not True
                    or appearance.starter is not False
                    or appearance.on_bench is not True
                )
                appearance.played = True
                appearance.starter = False
                appearance.on_bench = True
                appearance.substituted_in_minute = substituted_in
                appearance.minutes = max(0, 90 - substituted_in)
                if changed:
                    counts["bench_corrected"] += 1
            elif appearance is not None and appearance.played:
                changed = appearance.on_bench is not True
                appearance.starter = False
                appearance.on_bench = True
                if changed:
                    counts["bench_corrected"] += 1

        db.flush()
        return counts

    @staticmethod
    def _team_side(match, team_name):
        if same_team(match.home_team, team_name):
            return 1
        if same_team(match.away_team, team_name):
            return 2
        raise ValueError(
            f"La squadra {team_name} non corrisponde a "
            f"{match.home_team} - {match.away_team}."
        )

    @classmethod
    def _create_player(cls, db, lineup_player, team_name):
        team = next(
            (
                team for team in db.query(Team).all()
                if same_team(team.name, team_name)
            ),
            None,
        )
        if team is None:
            return None

        repository = PlayerRepository(db)
        repository.save(
            PlayerData(
                name=cls._full_name(lineup_player),
                external_source="diretta",
                external_id=lineup_player.external_id,
                profile_url=lineup_player.profile_url,
            ),
            team.id,
        )
        db.flush()
        return repository.get_by_external_id(
            "diretta", lineup_player.external_id
        )

    @staticmethod
    def _full_name(lineup_player):
        parts = (lineup_player.profile_url or "").split("/")
        try:
            slug = parts[parts.index("giocatore") + 1]
        except (ValueError, IndexError):
            return lineup_player.name
        return " ".join(
            token.capitalize() for token in slug.split("-")
        ) or lineup_player.name

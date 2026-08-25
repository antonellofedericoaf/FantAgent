from datetime import datetime
import unicodedata

from app.collectors.sofascore.collector import (
    SofascoreCollector,
)
from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    AppearanceAdvancedStat,
    Match,
    MatchExternalIdentity,
    MatchTeamLineup,
    Player,
    Team,
)
from app.normalization.season import football_season_from_date
from app.normalization.team_names import same_team


class SofascoreImportService:

    SOURCE = "sofascore"
    TEAM_ALIASES = {
        "ac milan": "milan",
        "fc internazionale milano": "inter",
        "inter milano": "inter",
        "ssc napoli": "napoli",
        "as roma": "roma",
        "ss lazio": "lazio",
    }

    def __init__(self, collector=None):
        self.collector = collector or SofascoreCollector()

    def collect_event(self, event_url):
        payload = self.collector.collect_event(event_url)
        db = SessionLocal()
        try:
            event = payload["event"]
            match, matched_by = self._match(db, event)
            if match is None:
                match = self._create_match(event, event_url)
                db.add(match)
                db.flush()
            else:
                self._update_match(match, event)

            identity = (
                db.query(MatchExternalIdentity)
                .filter(
                    MatchExternalIdentity.source == self.SOURCE,
                    MatchExternalIdentity.external_id
                    == str(event["id"]),
                )
                .first()
            )
            if identity is None:
                identity = MatchExternalIdentity(
                    match_id=match.id,
                    source=self.SOURCE,
                    external_id=str(event["id"]),
                    matched_by=matched_by,
                )
                db.add(identity)
            identity.match_id = match.id
            identity.source_url = event_url
            identity.last_seen_at = datetime.utcnow()

            lineups = payload.get("lineups") or {}
            incidents = (payload.get("incidents") or {}).get(
                "incidents", []
            )
            saved_players = 0
            players_with_statistics = 0
            formations = {}
            for side in ("home", "away"):
                team_data = event.get(f"{side}Team") or {}
                team_name = team_data.get("name")
                lineup = (
                    lineups.get(side)
                    or self._lineup_from_incidents(
                        incidents, side == "home"
                    )
                )
                if not team_name or not lineup:
                    continue
                formation = lineup.get("formation")
                formations[team_name] = formation
                self._save_team_lineup(
                    db,
                    match.id,
                    team_name,
                    formation,
                    lineup,
                )
                player_result = self._save_players(
                    db,
                    match,
                    team_name,
                    lineup,
                    incidents=incidents,
                    is_home=(side == "home"),
                )
                saved_players += player_result["saved"]
                players_with_statistics += player_result[
                    "with_statistics"
                ]

            db.commit()
            return {
                "event_id": str(event["id"]),
                "match_id": match.id,
                "match": (
                    f'{event["homeTeam"]["name"]} - '
                    f'{event["awayTeam"]["name"]}'
                ),
                "matched_by": matched_by,
                "lineups_available": bool(lineups),
                "statistics_available": bool(
                    payload.get("statistics")
                ),
                "incidents_available": bool(incidents),
                "players_saved": saved_players,
                "players_with_statistics": players_with_statistics,
                "formations": formations,
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def collect_team(
        self,
        team_id,
        team_url,
        season=None,
        limit=10,
    ):
        events = self.collector.discover_team_events(
            team_id,
            team_url,
        )
        selected = []
        for event in events:
            timestamp = datetime.fromtimestamp(
                event["startTimestamp"]
            )
            if (
                season
                and football_season_from_date(
                    timestamp.date()
                )
                != season
            ):
                continue
            if event.get("status", {}).get("type") != "finished":
                continue
            selected.append(event)
        selected.sort(
            key=lambda event: event["startTimestamp"],
            reverse=True,
        )
        results = []
        for event in selected[:limit]:
            custom_id = event.get("customId")
            event_id = event.get('id')
            home = event["homeTeam"].get("slug", "home")
            away = event["awayTeam"].get("slug", "away")
            if not custom_id:
                continue
            url = (
                "https://www.sofascore.com/football/match/"
                f'{away}-{home}/{custom_id}#id:{event_id}'
            )
            try:
                results.append(self.collect_event(url))
            except RuntimeError as error:
                results.append({
                    "event_id": str(event["id"]),
                    "match": (
                        f'{event["homeTeam"]["name"]} - '
                        f'{event["awayTeam"]["name"]}'
                    ),
                    "error": str(error),
                })
        return {
            "team_id": str(team_id),
            "season": season,
            "events_found": len(events),
            "events_selected": len(selected[:limit]),
            "imported": sum(
                "error" not in row for row in results
            ),
            "failed": sum(
                "error" in row for row in results
            ),
            "events": results,
        }

    def _match(self, db, event):
        external = (
            db.query(MatchExternalIdentity)
            .filter(
                MatchExternalIdentity.source == self.SOURCE,
                MatchExternalIdentity.external_id
                == str(event["id"]),
            )
            .first()
        )
        if external:
            return db.get(Match, external.match_id), "external_id"

        home = self._match_team_name(
            event["homeTeam"]["name"]
        )
        away = self._match_team_name(
            event["awayTeam"]["name"]
        )
        timestamp = datetime.fromtimestamp(
            event["startTimestamp"]
        )
        for match in db.query(Match).all():
            if (
                same_team(match.home_team, event["homeTeam"]["name"])
                and same_team(
                    match.away_team,
                    event["awayTeam"]["name"],
                )
                and match.date == timestamp.strftime("%d.%m.%y")
            ):
                return match, "teams_date"
        return None, "created"

    def _create_match(self, event, source_url):
        kickoff = datetime.fromtimestamp(
            event["startTimestamp"]
        )
        home_score = event.get("homeScore") or {}
        away_score = event.get("awayScore") or {}
        status_type = (
            event.get("status", {}).get("type", "")
        )
        return Match(
            date=kickoff.strftime("%d.%m.%y"),
            kickoff_at=kickoff.isoformat(),
            status=(
                "completed"
                if status_type == "finished"
                else "scheduled"
            ),
            competition=(
                event.get("tournament", {}).get("name")
            ),
            external_source=self.SOURCE,
            external_id=str(event["id"]),
            football_season=football_season_from_date(
                kickoff.date()
            ),
            competition_type=(
                "friendly"
                if "friendly" in (
                    event.get("tournament", {})
                    .get("name", "")
                    .casefold()
                )
                else "official"
            ),
            competition_scope="club",
            home_team=event["homeTeam"]["name"],
            away_team=event["awayTeam"]["name"],
            home_score=home_score.get("current"),
            away_score=away_score.get("current"),
            is_friendly=(
                "friendly" in (
                    event.get("tournament", {})
                    .get("name", "")
                    .casefold()
                )
            ),
            match_url=source_url,
        )

    @staticmethod
    def _update_match(match, event):
        status_type = event.get("status", {}).get("type")
        if status_type == "finished":
            match.status = "completed"
        home_score = event.get("homeScore") or {}
        away_score = event.get("awayScore") or {}
        if home_score.get("current") is not None:
            match.home_score = home_score["current"]
        if away_score.get("current") is not None:
            match.away_score = away_score["current"]

    def _save_team_lineup(
        self,
        db,
        match_id,
        team_name,
        formation,
        raw,
    ):
        row = (
            db.query(MatchTeamLineup)
            .filter(
                MatchTeamLineup.match_id == match_id,
                MatchTeamLineup.team_name == team_name,
                MatchTeamLineup.source == self.SOURCE,
            )
            .first()
        )
        if row is None:
            row = MatchTeamLineup(
                match_id=match_id,
                team_name=team_name,
                source=self.SOURCE,
            )
            db.add(row)
        row.formation = formation
        row.confirmed = bool(raw.get("confirmed", True))
        row.raw_data = raw
        row.collected_at = datetime.utcnow()

    def _save_players(
        self,
        db,
        match,
        team_name,
        lineup,
        incidents=None,
        is_home=None,
    ):
        resolved_team_name = self.TEAM_ALIASES.get(
            self._plain_name(team_name),
            team_name,
        )
        team = (
            db.query(Team)
            .filter(Team.name.ilike(resolved_team_name))
            .first()
        )
        if team is None:
            return {"saved": 0, "with_statistics": 0}
        players = (
            db.query(Player)
            .filter(
                Player.team_id == team.id,
                Player.status == "ACTIVE",
            )
            .all()
        )
        by_name = {
            self._name(player.name): player
            for player in players
        }
        saved = 0
        with_statistics = 0
        incident_stats = self._incident_player_stats(
            incidents or [], is_home
        )
        for item in lineup.get("players", []):
            source_player = item.get("player") or {}
            player = by_name.get(
                self._name(source_player.get("name", ""))
            )
            if player is None:
                continue
            substitute = bool(item.get("substitute"))
            stats = item.get("statistics") or {}
            inferred = incident_stats.get(
                self._name(source_player.get("name", "")), {}
            )
            appearance = (
                db.query(Appearance)
                .filter(
                    Appearance.match_id == match.id,
                    Appearance.player_id == player.id,
                    Appearance.source == self.SOURCE,
                )
                .first()
            )
            if appearance is None:
                appearance = Appearance(
                    match_id=match.id,
                    player_id=player.id,
                    source=self.SOURCE,
                )
                db.add(appearance)
                db.flush()
            appearance.starter = not substitute
            appearance.on_bench = substitute
            appearance.played = bool(
                not substitute
                or stats.get("minutesPlayed")
                or inferred.get("played")
            )
            minutes = stats.get("minutesPlayed")
            appearance.minutes = (
                minutes
                if minutes is not None
                else (
                    inferred.get("minutes")
                    if inferred.get("minutes") is not None
                    else (None if substitute else 90)
                )
            )
            appearance.rating = stats.get("rating")
            appearance.goals = stats.get(
                "goals", inferred.get("goals", 0)
            )
            appearance.assists = stats.get(
                "goalAssist", inferred.get("assists", 0)
            )
            advanced = (
                db.query(AppearanceAdvancedStat)
                .filter(
                    AppearanceAdvancedStat.appearance_id
                    == appearance.id,
                    AppearanceAdvancedStat.source
                    == self.SOURCE,
                )
                .first()
            )
            if advanced is None:
                advanced = AppearanceAdvancedStat(
                    appearance_id=appearance.id,
                    source=self.SOURCE,
                    raw_stats={},
                )
                db.add(advanced)
            stats_to_save = dict(stats)
            penalty_goals = inferred.get('penalty_goals', 0)
            if penalty_goals:
                stats_to_save['penaltyGoals'] = penalty_goals
            self._set_stats(advanced, stats_to_save)
            saved += 1
            if stats:
                with_statistics += 1
        return {
            "saved": saved,
            "with_statistics": with_statistics,
        }

    @classmethod
    def _lineup_from_incidents(cls, incidents, is_home):
        players = {}

        def add(player, substitute):
            name = (player or {}).get("name")
            if not name:
                return
            key = cls._name(name)
            current = players.get(key)
            if current is None:
                players[key] = {
                    "player": player,
                    "substitute": substitute,
                }
            elif substitute:
                current["substitute"] = True

        for incident in incidents:
            if (
                incident.get("isHome") is not None
                and bool(incident.get("isHome")) != is_home
            ):
                continue
            if incident.get("incidentType") == "substitution":
                add(incident.get("playerOut"), False)
                add(incident.get("playerIn"), True)
            elif incident.get("incidentType") == "goal":
                add(incident.get("player"), False)
                add(incident.get("assist1"), False)
                add(incident.get("assist2"), False)

        return {"players": list(players.values())} if players else {}

    @classmethod
    def _incident_player_stats(cls, incidents, is_home):
        players = {}
        match_end = max(
            [90]
            + [
                int(incident.get("time") or 0)
                for incident in incidents
                if (
                    incident.get("time") is not None
                    and incident.get("incidentType") != "period"
                )
            ]
        )

        def player_row(player):
            name = (player or {}).get("name")
            if not name:
                return None
            return players.setdefault(cls._name(name), {
                "played": False,
                "entered": None,
                "left": None,
                "goals": 0,
                "assists": 0,
                'penalty_goals': 0,
            })

        for incident in incidents:
            if (
                is_home is not None
                and incident.get("isHome") is not None
                and bool(incident.get("isHome")) != is_home
            ):
                continue
            minute = int(incident.get("time") or 0)
            incident_type = incident.get("incidentType")
            if incident_type == "substitution":
                entering = player_row(incident.get("playerIn"))
                leaving = player_row(incident.get("playerOut"))
                if entering is not None:
                    entering["played"] = True
                    entering["entered"] = minute
                if leaving is not None:
                    leaving["played"] = True
                    leaving["left"] = minute
            elif incident_type == "goal":
                scorer = player_row(incident.get("player"))
                if (
                    scorer is not None
                    and incident.get("incidentClass") != "missed"
                ):
                    scorer["played"] = True
                    if incident.get('incidentClass') == 'penalty':
                        scorer['penalty_goals'] += 1
                    scorer["goals"] += 1
                assistant = player_row(
                    incident.get("assist1")
                    or incident.get("assist2")
                )
                if assistant is not None:
                    assistant["played"] = True
                    assistant["assists"] += 1

        for row in players.values():
            if row["entered"] is not None:
                row["minutes"] = max(
                    0,
                    (row["left"] or match_end) - row["entered"],
                )
            elif row["left"] is not None:
                row["minutes"] = max(0, row["left"])
            else:
                row["minutes"] = None
        return players

    @staticmethod
    def _set_stats(row, stats):
        row.passes_attempted = stats.get("totalPass")
        row.passes_completed = stats.get("accuratePass")
        row.key_passes = stats.get("keyPass")
        row.shots = stats.get(
            "totalScoringAttempt",
            stats.get("totalShots"),
        )
        row.shots_on_target = stats.get("onTargetScoringAttempt")
        row.tackles = stats.get("totalTackle")
        row.interceptions = stats.get("interceptionWon")
        row.duels_won = stats.get("duelWon")
        row.rating = stats.get("rating")
        row.raw_stats = stats
        row.collected_at = datetime.utcnow()

    @staticmethod
    def _name(value):
        normalized = unicodedata.normalize(
            "NFKD",
            (value or "").casefold(),
        )
        plain = "".join(
                char
                for char in normalized
                if (
                    not unicodedata.combining(char)
                    and char.isalnum()
                    or char.isspace()
                )
            )
        return " ".join(sorted(plain.split()))

    @staticmethod
    def _plain_name(value):
        normalized = unicodedata.normalize(
            "NFKD",
            (value or "").casefold(),
        )
        plain = "".join(
            char
            for char in normalized
            if (
                not unicodedata.combining(char)
                and (char.isalnum() or char.isspace())
            )
        )
        return " ".join(plain.split())

    @classmethod
    def _match_team_name(cls, value):
        name = cls._plain_name(value)
        aliases = {
            "ac milan": "milan",
            "ssc napoli": "napoli",
            "as roma": "roma",
            "ss lazio": "lazio",
            "us lecce": "lecce",
            "fc internazionale milano": "inter",
            "inter milano": "inter",
        }
        return aliases.get(name, name)

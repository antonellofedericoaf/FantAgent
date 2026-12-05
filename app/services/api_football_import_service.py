from app.normalization.player_names import TRANSLITERATION
from datetime import datetime, timezone
import unicodedata
from sqlalchemy import text
from app.services.player_identity_service import match_strength, resolve_player_id

from app.collectors.api_football.collector import (
    ApiFootballCollector,
)
from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    AppearanceAdvancedStat,
    Match,
    MatchExternalIdentity,
    MatchTeamLineup,
    Player,
    PlayerExternalIdentity,
    Team,
)
from app.normalization.season import football_season_from_date
from app.normalization.team_names import same_team


class ApiFootballImportService:

    SOURCE = "api_football"
    TEAM_ALIASES = {
        "ac milan": "milan",
        "fc internazionale milano": "inter",
        "inter milano": "inter",
        "ssc napoli": "napoli",
        "as roma": "roma",
        "ss lazio": "lazio",
    }

    def __init__(self, collector=None, session_factory=None, enrich_new_profiles=True):
        self.enrich_new_profiles = enrich_new_profiles
        self.collector = collector or ApiFootballCollector()
        self.session_factory = session_factory or SessionLocal

    def collect_event(self, event_url, payload=None):
        payload = payload if payload is not None else self.collector.collect_event(event_url)
        event_url = payload["source_url"]
        db = self.session_factory()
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
                "details_complete": len(formations) == 2 and players_with_statistics >= 22,
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def store_fixture(self, event):
        db = self.session_factory()
        try:
            match, matched_by = self._match(db, event)
            url = self.collector.fixture_url(event["id"])
            if match is None:
                match = self._create_match(event, url)
                db.add(match)
                db.flush()
            else:
                self._update_match(match, event)
                match.kickoff_at = datetime.fromtimestamp(event["startTimestamp"], tz=timezone.utc).isoformat()
            identity = db.query(MatchExternalIdentity).filter(
                MatchExternalIdentity.source == self.SOURCE,
                MatchExternalIdentity.external_id == str(event["id"]),
            ).first()
            if identity is None:
                db.add(MatchExternalIdentity(match_id=match.id, source=self.SOURCE,
                       external_id=str(event["id"]), source_url=url, matched_by=matched_by))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def collect_team(self, team_id, team_url=None, season=None, limit=10):
        events = self.collector.discover_team_events(team_id, season=season)
        selected = sorted(
            (event for event in events if event.get("status", {}).get("type") == "finished"),
            key=lambda event: event["startTimestamp"], reverse=True,
        )[:limit]
        results = []
        for event in selected:
            try:
                results.append(self.collect_event(event["id"]))
            except RuntimeError as error:
                results.append({"event_id": str(event["id"]), "error": str(error)})
        return {"team_id": str(team_id), "season": season,
                "events_found": len(events), "events_selected": len(selected),
                "imported": sum("error" not in row for row in results),
                "failed": sum("error" in row for row in results), "events": results}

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
            event["startTimestamp"], tz=timezone.utc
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
            event["startTimestamp"], tz=timezone.utc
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
                if "friendl" in (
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
                "friendl" in (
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
        match.is_friendly = "friendl" in (event.get("tournament", {}).get("name", "").casefold())
        match.competition_type = "friendly" if match.is_friendly else "official"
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
            candidates = [candidate for candidate in db.query(Team).all() if same_team(candidate.name, team_name)]
            if len(candidates) == 1:
                team = candidates[0]
            elif candidates:
                raise ValueError("Identita squadra API-Football non univoca.")
            else:
                domestic = (match.competition or "").casefold().startswith("serie a")
                team = Team(name=team_name, country="Italy" if domestic else None, league="Serie A" if domestic else None)
                db.add(team)
                db.flush()
        players = (
            db.query(Player)
            .filter(
                Player.team_id == team.id,
                Player.status.is_distinct_from("MERGED"),
            )
            .all()
        )
        external_ids = [str((item.get("player") or {}).get("id")) for item in lineup.get("players", [])]
        profiles = {str(r.external_player_id): r.payload for r in db.execute(text("""
            SELECT DISTINCT ON (external_player_id) external_player_id,payload
            FROM api_football_datasets WHERE kind='player_profile'
              AND external_player_id::text=ANY(:ids) ORDER BY external_player_id,imported_at DESC,id DESC
        """), {"ids": external_ids})}
        occupied = {r.player_id: str(r.external_id) for r in db.query(PlayerExternalIdentity).filter(
            PlayerExternalIdentity.source == self.SOURCE
        ).all()}
        saved = 0
        with_statistics = 0
        incident_stats = self._incident_player_stats(
            incidents or [], is_home
        )
        for item in lineup.get("players", []):
            source_player = item.get("player") or {}
            external_id = source_player.get("id")
            identity = (
                db.query(PlayerExternalIdentity).filter(
                    PlayerExternalIdentity.source == self.SOURCE,
                    PlayerExternalIdentity.external_id == str(external_id),
                ).first()
                if external_id is not None else None
            )
            player = db.get(Player, resolve_player_id(db, identity.player_id)) if identity else None
            profile = profiles.get(str(external_id))
            if player is None and profile is None and external_id is not None and self.enrich_new_profiles:
                # Explicit imports may enrich a NEW identity; public GET views never download.
                response = self.collector.client.get("players/profiles", player=int(external_id))
                exact = [r.get("player") for r in response if (r.get("player") or {}).get("id") == int(external_id)]
                if len(exact) == 1:
                    profile = exact[0]
                    from app.services.api_football_dataset_store import ApiFootballDatasetStore
                    store = ApiFootballDatasetStore()
                    key = store.request_key("players/profiles", {"player": int(external_id)})
                    store.save_response(key, "players/profiles", {"player": int(external_id)}, response)
                    store.put([store.record(match.football_season, "player_profile", external_id, profile, key,
                                            player=int(external_id), temporal="current_snapshot")])
                    profiles[str(external_id)] = profile
            profile = profile or source_player
            if player is None:
                candidates = [p for p in players if match_strength(profile, p.name, True) >= 1
                              and occupied.get(p.id, str(external_id)) == str(external_id)]
                if not candidates:
                    candidates = [p for p in db.query(Player).filter(Player.status.is_distinct_from("MERGED")).all()
                                  if match_strength(profile, p.name) == 3
                                  and occupied.get(p.id, str(external_id)) == str(external_id)]
                if len(candidates) == 1:
                    player = candidates[0]
            official_name = " ".join(str(profile.get(k) or "").strip() for k in ("firstname", "lastname")).strip()
            if player is None and source_player.get("name"):
                player = Player(
                    name=official_name or source_player["name"], team_id=team.id, status="INACTIVE",
                    position={"G": "goalkeeper", "D": "defender", "M": "midfielder", "F": "forward"}.get(item.get("position")),
                    external_source=self.SOURCE, external_id=str(external_id) if external_id is not None else None,
                )
                db.add(player)
                db.flush()
                players.append(player)
            if player is None:
                continue
            if external_id is not None and identity is None:
                db.add(PlayerExternalIdentity(player_id=player.id, source=self.SOURCE, external_id=str(external_id)))
                occupied[player.id] = str(external_id)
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
            appearance.minutes = stats.get("minutesPlayed")
            appearance.on_bench = substitute and not appearance.played
            appearance.rating = stats.get("rating")
            appearance.goals = stats.get("goals")
            appearance.assists = stats.get("goalAssist")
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
            (value or "").translate(TRANSLITERATION).casefold(),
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
            (value or "").translate(TRANSLITERATION).casefold(),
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

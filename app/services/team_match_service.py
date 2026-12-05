from app.normalization.player_names import TRANSLITERATION
from datetime import datetime
from functools import lru_cache
import unicodedata
from sqlalchemy import or_,func,text

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance,
    AppearanceAdvancedStat,
    Match,
    MatchTeamLineup,
    Player,
    PlayerStat,
    PlayerTacticalProfile,
    PlayerTeamMembership,
    Team,
)
from app.normalization.team_names import (
    same_team,
)


class TeamMatchService:


    def list(
        self, team_name, season=None, scope="club",
        competition=None, friendlies_only=False, official_only=False,
    ):
        db = SessionLocal()
        try:
            query = db.query(Match).filter(

                Match.status == "completed"
            )
            if season:
                query = query.filter(
                    Match.football_season == season
                )
            if scope != "all":
                query = query.filter(
                    Match.competition_scope == scope
                )
            if competition:
                query = query.filter(Match.competition.ilike(f"%{competition}%"))
            if friendlies_only:
                query = query.filter(Match.is_friendly.is_(True))
            if official_only:
                query = query.filter(Match.is_friendly.is_(False))
            matches = [
                match
                for match in query.all()
                if (
                    same_team(match.home_team, team_name)
                    or same_team(match.away_team, team_name)
                )
            ]
            match_ids = [match.id for match in matches]
            # Count once for the selected fixtures, instead of two queries per match.
            played_counts = dict(db.query(Appearance.match_id,func.count(Appearance.id))
                .filter(Appearance.match_id.in_(match_ids),Appearance.source != "sofascore",
                    Appearance.played.is_(True),or_(Appearance.minutes.is_(None),
                    Appearance.minutes > 0,Appearance.starter.is_(True)))
                .group_by(Appearance.match_id).all())
            advanced_counts = dict(db.query(Appearance.match_id,func.count(AppearanceAdvancedStat.id))
                .join(Appearance,Appearance.id == AppearanceAdvancedStat.appearance_id)
                .filter(Appearance.match_id.in_(match_ids),Appearance.source != "sofascore",
                    AppearanceAdvancedStat.source != "sofascore")
                .group_by(Appearance.match_id).all())
            rows = []
            for match in matches:
                players = played_counts.get(match.id,0)
                advanced = advanced_counts.get(match.id,0)
                rows.append({
                    **self._match(match),
                    "players": players,
                    "players_with_advanced_stats": advanced,
                })
            return self._deduplicate(rows)
        finally:
            db.close()

    def detail(self, match_id):
        db = SessionLocal()
        try:
            match = db.query(Match).filter(
                Match.id == match_id
            ).first()
            if match is None:
                raise ValueError(
                    f"Partita non trovata: {match_id}"
                )
            equivalent_matches = self._equivalent_matches(
                db,
                match,
            )
            match_ids = [item.id for item in equivalent_matches]
            lineup_models = (
                db.query(MatchTeamLineup)
                .filter(
                    MatchTeamLineup.match_id.in_(match_ids),
                    MatchTeamLineup.source != "sofascore",
                )
                .order_by(MatchTeamLineup.team_name)
                .all()
            )
            from app.services.lineup_identity_service import LineupIdentityService
            identity = LineupIdentityService(db)
            lineup_players = []
            for lineup in lineup_models:
                for index, item in enumerate(
                    (lineup.raw_data or {}).get("players", [])
                ):
                    source_player = item.get("player") or {}
                    name = identity.player(lineup.source, source_player)["name"]
                    if not name:
                        continue
                    lineup_players.append({
                        "name": name,
                        "team": lineup.team_name,
                        "lineup_order": index,
                        "lineup_position": (
                            item.get("position")
                            or source_player.get("position")
                        ),
                        "substitute": bool(
                            item.get("substitute", False)
                        ),
                    })
            records = (
                db.query(
                    Player,
                    Team,
                    Appearance,
                    PlayerStat,
                    AppearanceAdvancedStat,
                )
                .join(
                    Appearance,
                    Appearance.player_id == Player.id,
                )
                .outerjoin(Team, Team.id == Player.team_id)
                .outerjoin(
                    PlayerStat,
                    PlayerStat.appearance_id == Appearance.id,
                )
                .outerjoin(
                    AppearanceAdvancedStat,
                    (AppearanceAdvancedStat.appearance_id == Appearance.id)
                    & (AppearanceAdvancedStat.source != "sofascore"),
                )
                .filter(
                    Appearance.match_id.in_(match_ids),
                    Appearance.source != "sofascore",
                )
                .order_by(
                    Appearance.starter.desc(),
                    Player.position,
                    Player.name,
                )
                .all()
            )
            try:
                selected_date = datetime.strptime(
                    match.date or "", "%d.%m.%y"
                ).date()
            except (TypeError, ValueError):
                selected_date = None
            historical_team_by_player = {}
            if selected_date:
                membership_rows = (
                    db.query(PlayerTeamMembership, Team)
                    .join(Team, Team.id == PlayerTeamMembership.team_id)
                    .filter(PlayerTeamMembership.player_id.in_({
                        record[0].id for record in records
                    }))
                    .all()
                )
                for membership, membership_team in sorted(
                    membership_rows,
                    key=lambda row: row[0].first_seen_on,
                    reverse=True,
                ):
                    if (
                        membership.first_seen_on <= selected_date
                        and (
                            membership.last_seen_on is None
                            or membership.last_seen_on >= selected_date
                        )
                    ):
                        historical_team_by_player.setdefault(
                            membership.player_id, membership_team.name
                        )
            tactical_profiles = (
                db.query(PlayerTacticalProfile)
                .filter(PlayerTacticalProfile.player_id.in_({
                    record[0].id for record in records
                }))
                .all()
            )
            tactical_by_player = {}
            for profile in sorted(
                tactical_profiles,
                key=lambda item: (
                    item.source != "fotmob",
                    item.source != "manual",
                ),
            ):
                tactical_by_player.setdefault(
                    profile.player_id, profile
                )
            from app.services.fixture_player_identity_service import fixture_identities
            identity_report = fixture_identities(db.get_bind())
            aliases = dict(db.execute(text("SELECT source_player_id,target_player_id FROM player_merges")).all())
            aliases.update(identity_report["links"])
            def canonical(pid):
                seen = set()
                while pid in aliases and pid not in seen:
                    seen.add(pid)
                    pid = aliases[pid]
                return pid
            display_names = identity_report["names"]
            merged_players = {}
            for player, team, appearance, stats, advanced in records:
                lineup_info = self._find_lineup_player(
                    player.name,
                    lineup_players,
                )
                raw = (
                    advanced.raw_stats
                    if advanced
                    else {}
                ) or {}
                candidate = {
                    "player_id": canonical(player.id),
                    "player": display_names.get(canonical(player.id),player.name),
                    "source_player_ids": [player.id],
                    "team": (
                        lineup_info.get("team")
                        or historical_team_by_player.get(player.id)
                        or (team.name if team else None)
                    ),
                    "position": (
                        lineup_info.get("lineup_position")
                        or player.position
                    ),
                    "general_role": player.role,
                    "tactical_primary": (
                        tactical_by_player[player.id].primary_position
                        if player.id in tactical_by_player else None
                    ),
                    "tactical_positions": (
                        tactical_by_player[player.id].positions
                        if player.id in tactical_by_player else []
                    ),
                    "lineup_order": lineup_info.get(
                        "lineup_order"
                    ),
                    "lineup_name": lineup_info.get("name"),
                    "source": appearance.source,
                    "starter": (
                        True
                        if (
                            lineup_info
                            and not lineup_info.get("substitute")
                        )
                        else appearance.starter
                    ),
                    "played": appearance.played,
                    "substituted_in_minute": (
                        appearance.substituted_in_minute
                    ),
                    "substituted_out_minute": (
                        appearance.substituted_out_minute
                    ),
                    "minutes": (
                        None
                        if (
                            appearance.starter
                            and appearance.minutes == 0
                        )
                        else appearance.minutes
                    ),
                    "goals": appearance.goals,
                    "penalty_goals": raw.get("penaltyGoals", 0),
                    "assists": appearance.assists,
                    "rating": (
                        advanced.rating
                        if advanced and advanced.rating is not None
                        else appearance.rating
                    ),
                    "yellow_cards": (
                        stats.yellow_cards if stats else None
                    ),
                    "red_cards": (
                        stats.red_cards if stats else None
                    ),
                    "saves": (
                        raw.get("saves")
                        if raw.get("saves") is not None
                        else (
                            stats.saves if stats else None
                        )
                    ),
                    "passes_completed": (
                        advanced.passes_completed
                        if advanced else None
                    ),
                    "passes_attempted": (
                        advanced.passes_attempted
                        if advanced else None
                    ),
                    "key_passes": (
                        advanced.key_passes if advanced else None
                    ),
                    "shots": (
                        advanced.shots if advanced else None
                    ),
                    "shots_on_target": (
                        advanced.shots_on_target
                        if advanced else None
                    ),
                    "tackles": (
                        advanced.tackles if advanced else None
                    ),
                    "interceptions": (
                        advanced.interceptions
                        if advanced else None
                    ),
                    "duels_won": (
                        advanced.duels_won if advanced else None
                    ),
                }
                if raw.get("api_football"):
                    from app.services.football_display_service import player_statistics
                    metrics = player_statistics(raw["api_football"],candidate)
                    candidate.update({key:value for key,value in metrics.items()
                                      if value is not None})
                existing_key = next((
                    key for key, value in merged_players.items()
                    if (
                        same_team(value.get("team"), candidate.get("team"))
                        and (value["player_id"]==candidate["player_id"] or self._same_person_names(
                            value.get("player"), candidate.get("player")
                        ))
                    )
                ), None)
                if existing_key is None:
                    merged_players[canonical(player.id)] = candidate
                else:
                    self._merge_player(
                        merged_players[existing_key], candidate
                    )
            merged_players = self._coalesce_fixture_players(merged_players)
            known_players = db.query(Player, Team).join(
                Team, Team.id == Player.team_id
            ).all()
            matched_lineup_names = {
                player.get("lineup_name")
                for player in merged_players.values()
                if player.get("lineup_name")
            }
            for lineup_player in lineup_players:
                if (
                    lineup_player["substitute"]
                    or lineup_player["name"]
                    in matched_lineup_names
                ):
                    continue
                from app.services.rating_comparison_service import compatible_names
                matched_ids = {row["player_id"] for row in merged_players.values()
                               if same_team(row.get("team"),lineup_player["team"])
                               and compatible_names(row.get("player"),lineup_player["name"])}
                if len(matched_ids)==1:
                    continue
                resolved_candidates = [
                    player for player, team in known_players
                    if same_team(team.name,lineup_player["team"])
                    and self._same_person_names(player.name,lineup_player["name"])
                ]
                resolved_ids = {canonical(player.id) for player in resolved_candidates}
                resolved_player = resolved_candidates[0] if len(resolved_ids)==1 else None
                if resolved_player and any(row["player_id"]==canonical(resolved_player.id)
                        and same_team(row.get("team"),lineup_player["team"])
                        for row in merged_players.values()):
                    continue
                synthetic_key = f"lineup:{lineup_player['team']}:" \
                    f"{lineup_player['name']}"
                merged_players[synthetic_key] = {
                    "player_id": (
                        canonical(resolved_player.id) if resolved_player else None
                    ),
                    "player": display_names.get(canonical(resolved_player.id),lineup_player["name"]) if resolved_player else lineup_player["name"],
                    "team": lineup_player["team"],
                    "position": lineup_player["lineup_position"],
                    "general_role": (
                        resolved_player.role if resolved_player else None
                    ),
                    "tactical_primary": None,
                    "tactical_positions": [],
                    "lineup_order": lineup_player["lineup_order"],
                    "general_role": (
                        resolved_player.role if resolved_player else None
                    ),
                    "tactical_primary": None,
                    "tactical_positions": [],
                    "lineup_name": lineup_player["name"],
                    "source": lineup_player.get("source") or "lineup",
                    "starter": True,
                    "played": True,
                    "minutes": None,
                    "goals": None,
                    "penalty_goals": None,
                    "assists": None,
                    "rating": None,
                    "yellow_cards": None,
                    "red_cards": None,
                    "saves": None,
                    "passes_completed": None,
                    "passes_attempted": None,
                    "key_passes": None,
                    "shots": None,
                    "shots_on_target": None,
                    "tackles": None,
                    "interceptions": None,
                    "duels_won": None,
                }
            merged_players = self._coalesce_fixture_players(merged_players)
            players = [
                player
                for player in merged_players.values()
                if (
                    player.get("played")
                    and (
                        player.get("minutes") is None
                        or player.get("minutes") > 0
                        or player.get("starter") is True
                    )
                )
            ]
            # Use fixture-side labels so AC Milan and Milan share one table.
            for row in players:
                row["team"] = next((side for side in [match.home_team, match.away_team]
                                    if same_team(row.get("team"), side)), row.get("team"))
            players.sort(key=lambda row: (
                0
                if same_team(row.get("team"), match.home_team)
                else 1,
                self._position_rank(row.get("position")),
                row.get("lineup_order")
                if row.get("lineup_order") is not None
                else 999,
                row.get("player") or "",
            ))
            lineups = [
                {
                    "team": next((side for side in [match.home_team, match.away_team] if same_team(lineup.team_name, side)), lineup.team_name),
                    "formation": lineup.formation,
                    "confirmed": lineup.confirmed,
                    "source": lineup.source,
                    "inferred": False,
                }
                for lineup in lineup_models
            ]
            lineups = [
                row for row in lineups if row.get("formation")
            ]
            for team_name in (match.home_team, match.away_team):
                if any(same_team(row["team"], team_name) for row in lineups):
                    continue
                fallback = self._latest_formation(db, team_name, match)
                if fallback:
                    lineups.append({
                        "team": team_name,
                        "formation": fallback.formation,
                        "confirmed": False,
                        "source": fallback.source,
                        "inferred": True,
                    })
            from app.services.vt90_service import Vt90Service
            vt90=Vt90Service(db.get_bind());lookup=vt90.load(match.football_season)
            for row in players:
                row.update(match_id=match.id,date=match.date,home_team=match.home_team,away_team=match.away_team)
            vt90.enrich(players,match.football_season,lookup=lookup)
            team_statistics = self._team_statistics(db,match_ids,match.home_team,match.away_team)
            return {
                **self._match(match),
                "merged_match_ids": match_ids,
                "sources": sorted({
                    item.external_source
                    for item in equivalent_matches
                    if item.external_source
                }),
                "lineups": lineups,
                "players": players,
                "team_statistics": team_statistics,
                "data_quality": {
                    "player_count": len(players),
                    "complete": len(players) >= 22,
                    "warning": (
                        None if len(players) >= 22 else
                        "Tabellino incompleto nelle fonti disponibili."
                    ),
                },
            }
        finally:
            db.close()

    @staticmethod
    def _team_statistics(db, match_ids, home, away):
        rows = db.execute(text("""SELECT payload FROM api_football_datasets
            WHERE local_match_id=ANY(:ids) AND kind='fixture_team_statistics'
            ORDER BY imported_at DESC,id DESC"""),{"ids":match_ids}).scalars()
        grouped = {home:{},away:{}}
        for payload in rows:
            blocks = [payload] if payload.get("team") else payload.get("statistics",[])
            for block in blocks:
                if not isinstance(block,dict):
                    continue
                team = next((name for name in (home,away) if same_team(name,(block.get("team") or {}).get("name"))),None)
                if not team:
                    continue
                for metric in block.get("statistics") or []:
                    if not isinstance(metric,dict) or not metric.get("type") or metric.get("value") is None:
                        continue
                    grouped[team].setdefault(metric["type"],metric["value"])
        return [{"team":name,"statistics":[{"type":key,"value":value} for key,value in metrics.items()]}
                for name,metrics in grouped.items() if metrics]

    @staticmethod
    def _equivalent_matches(db, selected):
        candidates = (
            db.query(Match)
            .filter(
                Match.date == selected.date,
                Match.competition_scope
                == selected.competition_scope,
            )
            .all()
        )
        equivalent = [
            match
            for match in candidates
            if TeamMatchService._same_fixture_teams(
                selected.home_team,
                selected.away_team,
                match.home_team,
                match.away_team,
            )
        ]
        return equivalent or [selected]

    @staticmethod
    def _merge_player(target, source):
        target_sources = set(str(target.get("source") or "").split("+"))
        source_sources = set(str(source.get("source") or "").split("+"))
        from app.normalization.player_names import is_abbreviated
        if is_abbreviated(target.get("player")) and source.get("player") and not is_abbreviated(source["player"]):
            target["player"] = source["player"]
        target["source_player_ids"] = sorted(set(target.get("source_player_ids",[])) | set(source.get("source_player_ids",[])))
        sources = {
            *str(target.get("source") or "").split("+"),
            *str(source.get("source") or "").split("+"),
        }
        target["source"] = "+".join(
            sorted(value for value in sources if value)
        )
        target["played"] = bool(
            target.get("played") or source.get("played")
        )
        advanced_row = (
            source if "api_football" in source_sources
            else target if "api_football" in target_sources
            else None
        )
        if (
            advanced_row is not None
            and advanced_row.get("starter") is not None
        ):
            target["starter"] = bool(
                advanced_row["starter"]
            )
        else:
            starter_values = {
                target.get("starter"),
                source.get("starter"),
            }
            if True in starter_values:
                target["starter"] = True
            elif False in starter_values:
                target["starter"] = False
            else:
                target["starter"] = None

        positive_minutes = [
            value
            for value in (
                target.get("minutes"),
                source.get("minutes"),
            )
            if value is not None and value > 0
        ]
        advanced_minutes = (
            advanced_row.get("minutes")
            if advanced_row is not None
            else None
        )
        target["minutes"] = (
            advanced_minutes
            if (
                advanced_minutes is not None
                and advanced_minutes > 0
                and advanced_row.get("played")
            )
            else (
                max(positive_minutes)
                if positive_minutes
                else None
            )
        )
        for field in (
            "rating",
            "yellow_cards",
            "red_cards",
            "saves",
            "passes_completed",
            "passes_attempted",
            "key_passes",
            "shots",
            "shots_on_target",
            "tackles",
            "interceptions",
            "duels_won", "duels_total", "duels_lost", "duels_won_percentage",
            "passes_failed", "pass_accuracy_percentage", "shots_on_target_percentage",
            "dribbles_attempted", "dribbles_successful", "dribbled_past",
            "blocks", "clearances", "fouls_committed", "fouls_suffered", "offsides",
            "goals_conceded", "penalties_scored", "penalties_saved", "penalties_missed",
            "penalties_won", "penalties_committed",
        ):
            if (
                target.get(field) is None
                and source.get(field) is not None
            ):
                target[field] = source[field]
        for field in ("goals", "penalty_goals", "assists"):
            values = [
                value
                for value in (
                    target.get(field),
                    source.get(field),
                )
                if value is not None
            ]
            target[field] = max(values) if values else None
        for field in ("team", "position", "lineup_order"):
            if (
                target.get(field) is None
                and source.get(field) is not None
            ):
                target[field] = source[field]

    @classmethod
    def _coalesce_fixture_players(cls, players):
        """One fixture only: mutually unique cross-provider names and participation."""
        from app.services.rating_comparison_service import compatible_names
        from collections import defaultdict
        values = list(players.values())
        options, reverse = defaultdict(set),defaultdict(set)
        for i,source in enumerate(values):
            source_providers = set(str(source.get("source") or "").split("+"))
            if source_providers!={"diretta"}:
                continue
            for j,target in enumerate(values):
                if set(str(target.get("source") or "").split("+"))!={"api_football"}:
                    continue
                if not same_team(source.get("team"),target.get("team")) or not compatible_names(source.get("player"),target.get("player")):
                    continue
                # Check ambiguity before comparing minutes, so coincidental minutes cannot disambiguate homonyms.
                options[i].add(j);reverse[j].add(i)
        dropped = set()
        for i,targets in options.items():
            if len(targets)!=1:
                continue
            j = next(iter(targets))
            if len(reverse[j])!=1:
                continue
            source,target = values[i],values[j]
            if any(row.get("minutes") is None or row.get("starter") is None for row in (source,target)):
                continue
            if abs(source["minutes"]-target["minutes"])>1 or bool(source["starter"])!=bool(target["starter"]):
                continue
            cls._merge_player(target,source)
            dropped.add(i)
        result = {}
        for i,row in enumerate(values):
            if i in dropped:
                continue
            existing = next((p for p in result.values() if row.get("player_id") is not None
                             and p.get("player_id")==row["player_id"]
                             and same_team(p.get("team"),row.get("team"))),None)
            if existing is None:
                result[i] = row
            else:
                cls._merge_player(existing,row)
        return result

    @classmethod
    def _same_person_names(cls, left, right):
        left_tokens = cls._person_tokens(left)
        right_tokens = cls._person_tokens(right)
        if len(left_tokens) < 2 or len(right_tokens) < 2:
            return left_tokens == right_tokens
        return (
            left_tokens == right_tokens
            or left_tokens.issubset(right_tokens)
            or right_tokens.issubset(left_tokens)
        )

    @staticmethod
    def _person_key(value):
        return "".join(sorted(
            TeamMatchService._person_tokens(value)
        ))

    @staticmethod
    @lru_cache(maxsize=16384)
    def _person_tokens(value):
        value = (value or "").translate(TRANSLITERATION).translate(str.maketrans({
            "ł": "l", "Ł": "l", "ø": "o", "Ø": "o",
            "đ": "d", "Đ": "d", "ð": "d", "Ð": "d",
            "ı": "i",
        }))
        normalized = unicodedata.normalize(
            "NFKD", value.casefold()
        )
        plain = "".join(
            character if character.isalnum() else " "
            for character in normalized
            if not unicodedata.combining(character)
        )
        return frozenset(plain.split())

    @classmethod
    def _find_lineup_player(cls, name, lineup_players):
        tokens = cls._person_tokens(name)
        exact = [
            row
            for row in lineup_players
            if cls._person_tokens(row["name"]) == tokens
        ]
        if len(exact) == 1:
            return exact[0]
        candidates = [
            row
            for row in lineup_players
            if cls._same_person_tokens(
                tokens,
                cls._person_tokens(row["name"]),
            )
        ]
        return candidates[0] if len(candidates) == 1 else {}

    @staticmethod
    def _same_person_tokens(left, right):
        common = left & right
        if not common:
            return False
        if left == right:
            return True
        if len(left) == 1 or len(right) == 1:
            return bool(
                (left <= right or right <= left)
                and any(len(token) >= 5 for token in common)
            )
        return bool(
            (
                len(common) >= 2
                or any(len(token) >= 5 for token in common)
            )
            and (
                left <= right
                or right <= left
                or any(len(token) >= 5 for token in common)
            )
        )

    @staticmethod
    def _position_rank(value):
        normalized = (value or "").casefold()
        if normalized in {"g", "p"} or any(
            word in normalized for word in ("port", "goalkeeper")
        ):
            return 0
        if normalized == "d" or any(
            word in normalized for word in ("dif", "defender", "back")
        ):
            return 1
        if normalized in {"m", "c"} or any(
            word in normalized for word in ("centr", "midfield")
        ):
            return 2
        if normalized in {"f", "a"} or any(
            word in normalized for word in ("att", "forward", "striker")
        ):
            return 3
        return 4

    @staticmethod
    def _match(match):
        score = (
            f"{match.home_score}-{match.away_score}"
            if (
                match.home_score is not None
                and match.away_score is not None
            )
            else "-"
        )
        return {
            "match_id": match.id,
            "external_match_id": match.external_id,
            "date": match.date,
            "kickoff_at": match.kickoff_at,
            "competition": match.competition,
            "season": match.football_season,
            "friendly": bool(match.is_friendly),
            "home_team": TeamMatchService._display_team(match.home_team),
            "away_team": TeamMatchService._display_team(match.away_team),
            "score": score,
            "source": match.external_source,
            "match_url": match.match_url,
        }

    @staticmethod
    def _latest_formation(db, team_name, selected_match):
        def parsed(value):
            try:
                return datetime.strptime(value or "", "%d.%m.%y")
            except (TypeError, ValueError):
                return datetime.min

        selected_date = parsed(selected_match.date)
        candidates = [
            (lineup, match)
            for lineup, match in (
                db.query(MatchTeamLineup, Match)
                .join(Match, Match.id == MatchTeamLineup.match_id)
                .filter(
                    MatchTeamLineup.formation.is_not(None),
                    MatchTeamLineup.source != "sofascore",
                )
                .all()
            )
            if (
                same_team(lineup.team_name, team_name)
                and match.id != selected_match.id
                and parsed(match.date) <= selected_date
            )
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda row: parsed(row[1].date))[0]

    @staticmethod
    def _display_team(value):
        return "La Coruña" if value == "A Coruna" else value

    @staticmethod
    def _same_match_team(first, second):
        return same_team(first, second)

    @staticmethod
    def _same_fixture_teams(home_a, away_a, home_b, away_b):
        return (
            TeamMatchService._same_match_team(home_a, home_b)
            and TeamMatchService._same_match_team(away_a, away_b)
        ) or (
            TeamMatchService._same_match_team(home_a, away_b)
            and TeamMatchService._same_match_team(away_a, home_b)
        )

    @staticmethod
    def _score_for_fixture(score, source_home, source_away, target_home, target_away):
        reversed_teams = (
            TeamMatchService._same_match_team(source_home, target_away)
            and TeamMatchService._same_match_team(source_away, target_home)
        )
        if not reversed_teams or not isinstance(score, str):
            return score
        parts = [part.strip() for part in score.split("-", 1)]
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            return score
        return f"{parts[1]}-{parts[0]}"

    @staticmethod
    def _deduplicate(rows):
        selected = []
        for row in rows:
            current_index = next((
                index
                for index, candidate in enumerate(selected)
                if (
                    candidate.get("date") == row.get("date")
                    and TeamMatchService._same_fixture_teams(
                        candidate.get("home_team"),
                        candidate.get("away_team"),
                        row.get("home_team"),
                        row.get("away_team"),
                    )
                )
            ), None)
            current = (
                selected[current_index]
                if current_index is not None
                else None
            )
            quality = (
                row.get("players_with_advanced_stats", 0),
                row.get("players", 0),
            )
            current_quality = (
                (
                    current.get(
                        "players_with_advanced_stats", 0
                    ),
                    current.get("players", 0),
                )
                if current
                else (-1, -1)
            )
            if current is None:
                selected.append(row)
            elif quality > current_quality:
                replacement = dict(row)
                if current.get("source") == "diretta" and current.get("score") not in {None, "-"}:
                    replacement["score"] = TeamMatchService._score_for_fixture(
                        current["score"],
                        current.get("home_team"),
                        current.get("away_team"),
                        replacement.get("home_team"),
                        replacement.get("away_team"),
                    )
                selected[current_index] = replacement
            elif row.get("source") == "diretta" and row.get("score") not in {None, "-"}:
                current["score"] = TeamMatchService._score_for_fixture(
                    row["score"],
                    row.get("home_team"),
                    row.get("away_team"),
                    current.get("home_team"),
                    current.get("away_team"),
                )
        return sorted(
            selected,
            key=lambda row: TeamMatchService._date_key(row),
            reverse=True,
        )

    @staticmethod
    def _date_key(row):
        if row.get("kickoff_at"):
            return row["kickoff_at"]
        try:
            return datetime.strptime(
                row.get("date") or "",
                "%d.%m.%y",
            ).isoformat()
        except ValueError:
            return ""

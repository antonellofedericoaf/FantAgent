from collections import defaultdict
from bisect import bisect_left, bisect_right
from contextlib import nullcontext
from datetime import date, datetime, time, timezone
from statistics import mean
import re

from sqlalchemy import or_, select

from app.collectors.api_football.team_resolver import ApiFootballTeamResolver
from app.services.api_football_stats_service import ApiFootballStatsService
from app.core.data_sources import API_FOOTBALL_SOURCE
from app.database.connection import SessionLocal
from app.database.models import Match, MatchExternalIdentity
from app.normalization.team_names import same_team


class PlayerFormService:

    MIN_MINUTES_PER_MATCH = 45
    WINDOW = 5
    MODEL_VERSION = "player_form_v2_api_coverage"
    ROLE_LABELS = {
        "goalkeeper": "Portieri",
        "defender": "Difensori",
        "midfielder": "Centrocampisti",
        "forward": "Attaccanti",
    }
    WEIGHTS = {
        "goalkeeper": {
            "average_rating": 0.35,
            "saves_per90": 0.40,
        },
        "defender": {
            "average_rating": 0.25,
            "tackles_per90": 0.20,
            "interceptions_per90": 0.20,
            "duels_per90": 0.15,
            "contributions_per90": 0.10,
        },
        "midfielder": {
            "average_rating": 0.25,
            "key_passes_per90": 0.20,
            "pass_accuracy": 0.15,
            "defensive_actions_per90": 0.10,
            "assists_per90": 0.10,
            "goals_per90": 0.10,
        },
        "forward": {
            "average_rating": 0.25,
            "goals_per90": 0.25,
            "assists_per90": 0.15,
            "shots_on_target_per90": 0.15,
            "key_passes_per90": 0.10,
        },
    }

    @classmethod
    def score_weights(cls, role=None):
        """Effective performance weights, as fractions summing to one.

        With no role, return all role mappings for API model metadata. Missing
        metrics are omitted per player and the available weights renormalized.
        """
        if role is None:
            return {name: cls.score_weights(name) for name in cls.WEIGHTS}
        if role not in cls.WEIGHTS:
            raise ValueError("Ruolo forma non valido.")
        total = sum(cls.WEIGHTS[role].values())
        return {metric: weight / total for metric, weight in cls.WEIGHTS[role].items()}

    def __init__(self, stats_service=None, resolver=None, fixture_loader=None):
        self.stats = stats_service or ApiFootballStatsService()
        self.resolver = resolver or ApiFootballTeamResolver()
        self.fixture_loader = fixture_loader or self._load_fixtures

    def _stats_for_request(self, season, **filters):
        batch = getattr(self.stats, "read_batch", None)
        return (
            batch(season=season, **filters)
            if callable(batch)
            else nullcontext(self.stats)
        )

    def rank(self, season, role=None, window=WINDOW, trend=None, target_date=None):
        if role and role not in self.WEIGHTS:
            raise ValueError("Ruolo forma non valido.")
        if trend not in {None, "rising", "falling"}:
            raise ValueError("Vista andamento non valida.")
        window = max(1, min(int(window), 30))
        grouped = self._played_rows(season, target_date=target_date)
        current_players, previous_players = [], []
        for (player_id, player, team), rows in grouped.items():
            if rows[0]["_team_match_count"] < window * (2 if trend else 1):
                continue
            current_rows = [r for r in rows if r["_team_match_index"] < window]
            previous_rows = [
                r for r in rows if window <= r["_team_match_index"] < window * 2
            ]
            if not current_rows:
                continue
            position = current_rows[0].get("position")
            player_role = self._role(position)
            if player_role not in self.WEIGHTS or (role and player_role != role):
                continue
            # A per-90 ranking requires the existing minimum exposure, measured
            # against actual team fixtures rather than personal appearances.
            if sum(r.get("minutes") or 0 for r in current_rows) < window * self.MIN_MINUTES_PER_MATCH:
                continue
            if trend and sum(r.get("minutes") or 0 for r in previous_rows) < window * self.MIN_MINUTES_PER_MATCH:
                continue
            current_players.append(self._metrics(
                player_id, player, team, position, player_role, current_rows,
                team_match_count=window,
            ))
            if trend:
                previous_players.append(self._metrics(
                    player_id, player, team, position, player_role, previous_rows,
                    team_match_count=window,
                ))

        # Both windows share a reference distribution so the trend is not a
        # difference of independently rescaled rankings.
        comparable_metrics = {}
        if trend:
            for current, previous in zip(current_players, previous_players):
                common = {
                    metric for metric in self.WEIGHTS[current["role"]]
                    if current.get(metric) is not None and previous.get(metric) is not None
                }
                comparable_metrics[id(current)] = common
                comparable_metrics[id(previous)] = common
        self._score(current_players + previous_players, comparable_metrics=comparable_metrics)
        if not trend:
            return sorted(
                [r for r in current_players if r["form_score"] is not None],
                key=lambda r: (r["form_score"], r["average_rating"] or 0, r["minutes"]),
                reverse=True,
            )
        previous_by_player = {
            (r["player_id"], r["team"]): r for r in previous_players
        }
        results = []
        for current in current_players:
            previous = previous_by_player[(current["player_id"], current["team"])]
            if current["form_score"] is None or previous["form_score"] is None:
                continue
            delta = round(current["form_score"] - previous["form_score"], 1)
            if (trend == "rising" and delta <= 0) or (trend == "falling" and delta >= 0):
                continue
            current.update(
                previous_score=previous["form_score"],
                previous_rating=previous["average_rating"],
                previous_starter_percentage=previous["starter_percentage"],
                previous_confidence=previous["confidence"],
                trend_delta=delta, trend=trend,
            )
            results.append(current)
        return sorted(results, key=lambda r: r["trend_delta"], reverse=trend == "rising")

    def league_aggregate(
        self,
        season,
        player_name=None,
        competition=None,
        friendlies_only=False,
        official_only=False,
        sort_by="rating",
        order="desc",
    ):
        rows = []
        try:
            teams = self.resolver.league("Serie-A", season=season)
        except TypeError:
            # Compatibilit? con resolver personalizzati e test legacy.
            teams = self.resolver.league("Serie-A")
        with self._stats_for_request(
            season, competition=competition,
            friendlies_only=friendlies_only, official_only=official_only,
        ) as stats:
            for team in teams:
                team_rows = stats.aggregate(
                    team_name=team.name,
                    season=season,
                    player_name=player_name,
                    competition=competition,
                    friendlies_only=friendlies_only,
                    official_only=official_only,
                    sort_by=sort_by,
                    order=order,
                )
                for row in team_rows:
                    row["team"] = team.name
                rows.extend(team_rows)
        deduplicated = {}
        for row in rows:
            key = row.get("player_id") or (
                row.get("player", "").casefold(),
                row.get("position"),
            )
            current = deduplicated.get(key)
            score = (
                row.get("appearances") or 0,
                row.get("minutes") or 0,
                row.get("rating_sample_size") or 0,
            )
            current_score = (
                current.get("appearances") or 0,
                current.get("minutes") or 0,
                current.get("rating_sample_size") or 0,
            ) if current else (-1, -1, -1)
            if score > current_score:
                deduplicated[key] = row
        return ApiFootballStatsService._sort(
            list(deduplicated.values()), sort_by=sort_by, order=order,
        )
    def league_stats(self, season, player_name=None, competition=None,
                     friendlies_only=False, official_only=False,
                     sort_by="date", order="desc", limit=5000):
        try:
            teams = self.resolver.league("Serie-A", season=season)
        except TypeError:
            teams = self.resolver.league("Serie-A")
        unique = {}
        with self._stats_for_request(
            season, competition=competition,
            friendlies_only=friendlies_only, official_only=official_only,
        ) as stats:
            for team in teams:
                team_rows = stats.list(
                    team_name=team.name, season=season,
                    player_name=player_name, competition=competition,
                    friendlies_only=friendlies_only,
                    official_only=official_only,
                    sort_by=sort_by, order=order, limit=1_000_000,
                )
                for row in team_rows:
                    row["team"] = team.name
                    key = (
                        row.get("match_id"),
                        row.get("player_id") or row.get("player"),
                    )
                    unique.setdefault(key, row)
        return ApiFootballStatsService._sort(
            list(unique.values()), sort_by=sort_by, order=order,
        )[:limit]


    def _load_fixtures(self, season):
        """Local calendar, including completed fixtures with no player stats.

        A canonical match may be owned by Diretta and linked to API-Football.
        Its API identity is sufficient; legacy-only fixtures are never used.
        """
        db = SessionLocal()
        try:
            matches = db.query(Match).filter(
                Match.football_season == season,
                Match.status == "completed",
                Match.competition_scope == "club",
                or_(
                    Match.external_source == API_FOOTBALL_SOURCE,
                    Match.id.in_(select(MatchExternalIdentity.match_id).where(
                        MatchExternalIdentity.source == API_FOOTBALL_SOURCE,
                    )),
                ),
            ).all()
            return [{
                "match_id": m.id, "kickoff_at": m.kickoff_at, "date": m.date,
                "home_team": m.home_team, "away_team": m.away_team,
                "football_season": m.football_season, "status": m.status,
                "competition": m.competition,
                "competition_scope": m.competition_scope, "is_friendly": m.is_friendly,
                "source": API_FOOTBALL_SOURCE,
            } for m in matches]
        finally:
            db.close()

    def _played_rows(self, season, target_date=None, competition=None, official_only=False, include_uncovered=False):
        grouped = defaultdict(list)
        cutoff = self._cutoff(target_date)
        fixtures = [
            r for r in self.fixture_loader(season)
            if r.get("source") == API_FOOTBALL_SOURCE
            and r.get("football_season") == season
            and r.get("status") == "completed"
            and r.get("competition_scope") == "club"
            and (not competition or re.sub(r"\s*\([^)]*\)\s*$", "", r.get("competition") or "").strip().casefold() == competition.casefold())
            and (not official_only or not (r.get("is_friendly") or "friendl" in (r.get("competition") or "").casefold() or "amichevol" in (r.get("competition") or "").casefold()))
            and (include_uncovered or r.get("statistics_available", True))
            and self._row_date_key(r) > 0
            and self._row_date_key(r) < cutoff
        ]
        try:
            teams = self.resolver.league("Serie-A", season=season)
        except TypeError:
            teams = self.resolver.league("Serie-A")
        with self._stats_for_request(season) as stats:
            for team in teams:
                # Exact canonical side ownership preserves youth-team distinctions.
                team_matches = {
                    r["match_id"]: r for r in fixtures
                    if same_team(team.name, r.get("home_team"))
                    or same_team(team.name, r.get("away_team"))
                }
                ordered = sorted(team_matches, key=lambda key: self._row_date_key(team_matches[key]), reverse=True)
                if not ordered:
                    continue
                indexes = {key: i for i, key in enumerate(ordered)}
                fixture_dates = [self._date_iso(team_matches[k]) for k in ordered]
                unique = {}
                for row in stats.list(
                    team_name=team.name, season=season, sort_by="date",
                    order="desc", limit=1_000_000,
                ):
                    match_id = row.get("match_id")
                    if (
                        row.get("source") != API_FOOTBALL_SOURCE
                        or row.get("football_season") != season
                        or row.get("competition_scope") != "club"
                        or match_id not in indexes
                        or not (0 < self._row_date_key(row) < cutoff)
                        or row.get("player_status", "ACTIVE") != "ACTIVE"
                    ):
                        continue
                    # The reader resolves the player's side using provider
                    # lineups. Do not replace it with current roster ownership.
                    if row.get("team") and not same_team(row["team"], team.name):
                        continue
                    if row.get("home_team") and not (
                        same_team(row["home_team"], team.name)
                        or same_team(row.get("away_team"), team.name)
                    ):
                        continue
                    player_key = (row.get("player_id"), row["player"], team.name)
                    key = (*player_key, match_id)
                    quality = sum(row.get(field) is not None for field in (
                        "minutes", "rating", "goals", "assists", "key_passes",
                        "shots_on_target", "tackles", "interceptions", "duels_won", "saves",
                    ))
                    if key not in unique or quality > unique[key][0]:
                        unique[key] = (quality, row, player_key)
                for _, row, player_key in unique.values():
                    grouped[player_key].append({
                        **row, "team": team.name,
                        "_team_match_index": indexes[row["match_id"]],
                        "_team_match_count": len(ordered),
                        "_team_fixture_dates": fixture_dates,
                        "_team_fixture_coverage": [team_matches[k].get("statistics_available",True) for k in ordered],
                        "_team_latest_date": self._date_iso(team_matches[ordered[0]]),
                    })
        for rows in grouped.values():
            rows.sort(key=lambda r: r["_team_match_index"])
        return grouped

    @staticmethod
    def _timestamp(value):
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            parsed = datetime.combine(value, time.min)
        else:
            parsed = None
            try:
                parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            except (TypeError, ValueError):
                for pattern in ("%d.%m.%y", "%d.%m.%Y"):
                    try:
                        parsed = datetime.strptime(str(value), pattern)
                        break
                    except ValueError:
                        continue
        if parsed is None:
            return 0
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()

    @classmethod
    def _row_date_key(cls, row):
        return cls._timestamp(row.get("kickoff_at") or row.get("date"))

    @classmethod
    def _date_iso(cls, row):
        stamp = cls._row_date_key(row)
        return datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp else None

    @classmethod
    def _cutoff(cls, target_date):
        if target_date is None:
            return datetime.now(timezone.utc).timestamp()
        stamp = cls._timestamp(target_date)
        if not stamp:
            raise ValueError("Data obiettivo non valida.")
        # Strictly before target kickoff/day: its result must never be visible.
        return stamp

    def _metrics(self, player_id, player, team, position, role, rows,
                 team_match_count=None):
        team_matches = team_match_count or len(rows)
        played = [r for r in rows if (r.get("minutes") or 0) > 0]
        minutes = sum(r["minutes"] for r in played)
        known_participation = [
            r for r in rows if r.get("played") is not None or r.get("minutes") is not None
        ]
        appearance_count = sum(
            r.get("played") is True or (r.get("minutes") or 0) > 0
            for r in known_participation
        )
        expected_minutes = team_matches * 90
        support = {}

        def observed(fields):
            return [
                r for r in played
                if all(r.get(f) is not None for f in fields)
            ]

        def total(field):
            values = [r[field] for r in played if r.get(field) is not None]
            return sum(values) if values else None

        def per90(metric, *fields):
            sample = observed(fields)
            exposure = sum(r["minutes"] for r in sample)
            support[metric] = min(exposure, expected_minutes)
            return (round(sum(sum(r[f] for f in fields) for r in sample) * 90 / exposure, 4)
                    if exposure else None)

        ratings = [r["rating"] for r in played if r.get("rating") is not None]
        support["average_rating"] = min(
            sum(r["minutes"] for r in played if r.get("rating") is not None),
            expected_minutes,
        )
        pass_rows = observed(("passes_attempted", "passes_completed"))
        attempted = sum(r["passes_attempted"] for r in pass_rows)
        completed = sum(r["passes_completed"] for r in pass_rows)
        support["pass_accuracy"] = min(
            sum(r["minutes"] for r in pass_rows if r["passes_attempted"] > 0),
            expected_minutes,
        )
        known_starts = [r for r in rows if r.get("starter") is not None]
        starts = sum(bool(r["starter"]) for r in known_starts)
        return {
            "model_version": self.MODEL_VERSION,
            "source": API_FOOTBALL_SOURCE,
            "player_id": player_id, "player": player, "team": team,
            "position": position, "role": role, "role_label": self.ROLE_LABELS[role],
            "matches": appearance_count, "team_matches": team_matches,
            "minutes": minutes,
            "minutes_per_game": round(minutes / team_matches, 1) if team_matches else None,
            "starts": starts,
            "starter_percentage": round(starts / team_matches * 100, 1) if known_starts else None,
            "starter_coverage": round(len(known_starts) / team_matches * 100, 1) if team_matches else 0,
            "playing_probability": (round(appearance_count / team_matches * 100, 1)
                                    if team_matches and len(known_participation) == team_matches
                                    else None),
            "playing_probability_kind": "empirical_frequency_not_calibrated",
            "observed_playing_percentage": round(appearance_count / team_matches * 100, 1) if team_matches else None,
            "expected_bonus": None,
            "playing_coverage": round(len(known_participation) / team_matches * 100, 1) if team_matches else 0,
            "average_rating": round(mean(ratings), 2) if ratings else None,
            "rating_sample_size": len(ratings),
            "goals": total("goals"), "penalty_goals": total("penalty_goals"),
            "assists": total("assists"),
            "goals_per90": per90("goals_per90", "goals"),
            "assists_per90": per90("assists_per90", "assists"),
            "contributions_per90": per90("contributions_per90", "goals", "assists"),
            "saves_per90": per90("saves_per90", "saves"),
            "tackles_per90": per90("tackles_per90", "tackles"),
            "interceptions_per90": per90("interceptions_per90", "interceptions"),
            "duels_per90": per90("duels_per90", "duels_won"),
            "defensive_actions_per90": per90("defensive_actions_per90", "tackles", "interceptions"),
            "key_passes_per90": per90("key_passes_per90", "key_passes"),
            "shots_on_target_per90": per90("shots_on_target_per90", "shots_on_target"),
            "pass_accuracy": round(completed / attempted * 100, 1) if attempted else None,
            "metric_minutes": support,
            "last_observed_at": self._date_iso(played[0]) if played else None,
            "latest_team_fixture_at": rows[0].get("_team_latest_date") if rows else None,
            "normalization": "role_midrank_percentile_with_exposure_shrinkage",
            # The window provides recency; a fitted time-decay parameter needs
            # chronological validation and is deliberately not invented here.
            "recency_method": "team_fixture_window",
        }

    def _score(self, players, comparable_metrics=None):
        comparable_metrics = comparable_metrics or {}
        by_role = defaultdict(list)
        for player in players:
            by_role[player["role"]].append(player)
        for role, rows in by_role.items():
            weights = self.score_weights(role)
            adjusted = {id(r): {} for r in rows}
            for metric in weights:
                observed = [
                    r for r in rows if r.get(metric) is not None
                    and metric in comparable_metrics.get(id(r), weights)
                ]
                # Exposure-weighted role average, with the original five-game
                # eligibility minimum as prior minutes (no new tuned weight).
                exposure = sum(r.get("metric_minutes", {}).get(metric, r.get("minutes", 0)) for r in observed)
                baseline = (sum(
                    r[metric] * r.get("metric_minutes", {}).get(metric, r.get("minutes", 0))
                    for r in observed
                ) / exposure) if exposure else None
                for row in observed:
                    value = row[metric]
                    sample = row.get("metric_minutes", {}).get(metric, row.get("minutes", 0))
                    if metric.endswith("_per90") and baseline is not None:
                        prior = self.WINDOW * self.MIN_MINUTES_PER_MATCH
                        value = (value * sample + baseline * prior) / (sample + prior)
                    adjusted[id(row)][metric] = value
            peer_values = {metric: sorted(adjusted[id(peer)][metric] for peer in rows if metric in adjusted[id(peer)]) for metric in weights}
            for row in rows:
                components, total_score, available_weight, coverage = {}, 0, 0, 0
                expected_minutes = row.get("team_matches", self.WINDOW) * 90
                for metric, weight in weights.items():
                    value = adjusted[id(row)].get(metric)
                    if value is None:
                        components[metric] = None
                        continue
                    peers = peer_values[metric]
                    # Midranks resist a single extreme per-90 outlier, unlike
                    # min/max scaling, and treat ties identically.
                    percentile = 100 * (
                        bisect_left(peers, value) + 0.5 * (bisect_right(peers, value)-bisect_left(peers, value))
                    ) / len(peers)
                    if metric in getattr(self, "LOWER_IS_BETTER", set()):
                        percentile = 100 - percentile
                    components[metric] = round(percentile, 1)
                    total_score += percentile * weight
                    available_weight += weight
                    sample = row.get("metric_minutes", {}).get(metric, row.get("minutes", 0))
                    coverage += (weight * min(1, sample / expected_minutes)
                                 * min(1, sample / (self.WINDOW * self.MIN_MINUTES_PER_MATCH))
                                 if expected_minutes else 0)
                row["form_score"] = round(total_score / available_weight, 1) if available_weight else None
                row["confidence"] = round(100 * coverage / sum(weights.values()), 1)
                row["confidence_kind"] = "metric_coverage_and_minimum_exposure"
                row["components"] = components

    @staticmethod
    def _role(position):
        value = (position or "").casefold()
        if (
            value in {"g", "p"}
            or "port" in value
            or "goalkeeper" in value
        ):
            return "goalkeeper"
        if value == "d" or "dif" in value or "defender" in value:
            return "defender"
        if (
            value in {"m", "c"}
            or "centr" in value
            or "midfield" in value
        ):
            return "midfielder"
        if (
            value in {"f", "a"}
            or "att" in value
            or "forward" in value
        ):
            return "forward"
        return None

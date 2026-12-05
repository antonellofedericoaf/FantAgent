from app.normalization.player_names import TRANSLITERATION
from app.core.data_sources import ADVANCED_SOURCES, source_priority
from collections import defaultdict
from datetime import datetime
import unicodedata

from app.database.connection import SessionLocal
from app.database.models import Match, MatchTeamLineup
from app.normalization.team_names import same_team


class RecentTacticalRoleService:

    WINDOW = 5
    FORMATION_ROLES = {
        "4-3-3": (
            "goalkeeper", "right_back", "centre_back",
            "centre_back", "left_back", "central_midfield",
            "central_midfield", "central_midfield",
            "right_winger", "centre_forward", "left_winger",
        ),
        "3-4-3": (
            "goalkeeper", "centre_back", "centre_back",
            "centre_back", "right_wing_back", "central_midfield",
            "central_midfield", "left_wing_back",
            "right_winger", "centre_forward", "left_winger",
        ),
        "3-5-2": (
            "goalkeeper", "centre_back", "centre_back",
            "centre_back", "right_wing_back", "central_midfield",
            "central_midfield", "central_midfield",
            "left_wing_back", "centre_forward", "centre_forward",
        ),
        "4-2-3-1": (
            "goalkeeper", "right_back", "centre_back",
            "centre_back", "left_back", "defensive_midfield",
            "defensive_midfield", "right_winger",
            "attacking_midfield", "left_winger", "centre_forward",
        ),
        "4-4-2": (
            "goalkeeper", "right_back", "centre_back",
            "centre_back", "left_back", "right_midfield",
            "central_midfield", "central_midfield",
            "left_midfield", "centre_forward", "centre_forward",
        ),
        "3-4-2-1": (
            "goalkeeper", "centre_back", "centre_back",
            "centre_back", "right_wing_back", "central_midfield",
            "central_midfield", "left_wing_back",
            "attacking_midfield", "attacking_midfield",
            "centre_forward",
        ),
    }

    def find(self, team_name, season=None):
        db = SessionLocal()
        try:
            query = (
                db.query(MatchTeamLineup, Match)
                .join(Match, Match.id == MatchTeamLineup.match_id)
                .filter(
                    MatchTeamLineup.source.in_(ADVANCED_SOURCES),
                    Match.status == "completed",
                    Match.competition_scope == "club",
                )
            )
            if season:
                query = query.filter(Match.football_season == season)
            rows = [
                (lineup, match)
                for lineup, match in query.all()
                if same_team(lineup.team_name, team_name)
                and lineup.formation in self.FORMATION_ROLES
            ]
            rows.sort(
                key=lambda row: (self._date_key(row[1].date), -source_priority(row[0].source)),
                reverse=True,
            )
            usable = []
            seen_matches = set()
            for lineup, match in rows:
                if match.id in seen_matches:
                    continue
                seen_matches.add(match.id)
                starters = [
                    item
                    for item in ((lineup.raw_data or {}).get("players") or [])
                    if not item.get("substitute")
                ]
                roles = self.FORMATION_ROLES[lineup.formation]
                if len(starters) < len(roles):
                    continue
                usable.append((starters[:11], roles, match.date))
                if len(usable) == self.WINDOW:
                    break

            scores = defaultdict(lambda: defaultdict(float))
            counts = defaultdict(lambda: defaultdict(int))
            latest = {}
            for recency, (starters, roles, _) in enumerate(usable):
                weight = self.WINDOW - recency
                for item, role in zip(starters, roles):
                    name = ((item.get("player") or {}).get("name") or "").strip()
                    if not name:
                        continue
                    key = self.normalize_name(name)
                    scores[key][role] += weight
                    counts[key][role] += 1
                    latest.setdefault((key, role), recency)

            result = {}
            for key, role_scores in scores.items():
                role = max(
                    role_scores,
                    key=lambda value: (
                        role_scores[value],
                        counts[key][value],
                        -latest[(key, value)],
                    ),
                )
                top_count = counts[key][role]
                tied = sum(
                    1 for value in counts[key].values()
                    if value == top_count
                ) > 1
                if top_count < 4 or tied:
                    continue
                result[key] = {
                    "recent_tactical_position": role,
                    "recent_tactical_sample": sum(counts[key].values()),
                    "recent_tactical_counts": dict(counts[key]),
                }
            return result
        finally:
            db.close()

    @staticmethod
    def normalize_name(value):
        plain = unicodedata.normalize("NFKD", (value or "").translate(TRANSLITERATION))
        plain = "".join(
            char for char in plain
            if not unicodedata.combining(char)
        ).casefold().strip()
        return " ".join(sorted(plain.split()))

    @staticmethod
    def _date_key(value):
        try:
            return datetime.strptime(value, "%d.%m.%y")
        except (TypeError, ValueError):
            return datetime.min

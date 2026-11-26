import re
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy.exc import ProgrammingError

from app.database.connection import SessionLocal
from app.database.models import Match, MatchTeamLineup
from app.normalization.team_names import canonical_team_name, same_team as normalized_same_team
from app.normalization.season import parse_diretta_date, football_season_from_date


def same_squad(left, right):
    """Keep every youth age group and reserve/women side separate."""
    def category(value):
        name = canonical_team_name(value)
        ages = frozenset(re.findall(r"\b(?:u|under)\s*(\d{1,2})\b", name))
        markers = frozenset(name.split()) & {
            "primavera", "b", "c", "ii", "iii", "riserve", "reserves",
            "femminile", "women", "femminili",
        }
        return ages, markers

    return category(left) == category(right) and normalized_same_team(left, right)


class FormationHistoryService:
    # A holding midfielder plus four midfielders is the 3-5-2 family.
    # This maps the shape only, never the ordering of individual player roles.
    FORMATION_FAMILIES = {"3-1-4-2": "3-5-2"}
    EVIDENCE_SOURCES = ("diretta", "api_football")

    @classmethod
    def formation_family(cls, value):
        compact = str(value or "").replace("-", "").replace(" ", "")
        known = {
            "433": "4-3-3", "343": "3-4-3", "352": "3-5-2",
            "4231": "4-2-3-1", "442": "4-4-2", "3421": "3-4-2-1",
            "3142": "3-1-4-2",
        }
        observed = known.get(compact, value)
        return cls.FORMATION_FAMILIES.get(observed, observed)

    @staticmethod
    def context(db, team_name, season=None, target_external_match_id=None):
        target = None
        cutoff = date.today() + timedelta(days=1)
        if target_external_match_id:
            matches = db.query(Match).filter(
                Match.external_id == target_external_match_id,
                Match.external_source.in_(FormationHistoryService.EVIDENCE_SOURCES),
            ).all()
            matches = [
                match for match in matches
                if same_squad(match.home_team, team_name)
                or same_squad(match.away_team, team_name)
            ]
            if len(matches) != 1:
                raise ValueError("Partita bersaglio assente o ambigua per la squadra.")
            target = matches[0]
            target_date = FormationHistoryService._date(target)
            if target_date is None:
                raise ValueError("Data della partita bersaglio non valida.")
            if season and target.football_season != season:
                raise ValueError("Partita bersaglio fuori dalla stagione richiesta.")
            season = season or target.football_season
            # Date-only appearances cannot establish ordering within the target day.
            cutoff = min(cutoff, target_date)
        season = season or football_season_from_date(min(date.today(), cutoff))
        return target, season, cutoff

    @classmethod
    def matches_scope(
        cls, match, team_name, season, cutoff, competition_scope="club",
        competition=None, official_only=False, friendlies_only=False,
    ):
        played_on = cls._date(match)
        return bool(
            match.status == "completed"
            and match.external_source in cls.EVIDENCE_SOURCES
            and played_on and played_on < cutoff
            and (not season or match.football_season == season)
            and (competition_scope == "all"
                 or match.competition_scope == competition_scope)
            and (not competition
                 or competition.casefold() in (match.competition or "").casefold())
            and (not official_only or match.is_friendly is False)
            and (not friendlies_only or match.is_friendly is True)
            and (same_squad(match.home_team, team_name)
                 or same_squad(match.away_team, team_name))
        )

    def observations(
        self, db, team_name, season=None, competition_scope="club",
        competition=None, official_only=False, friendlies_only=False,
        target_external_match_id=None,
    ):
        target, season, cutoff = self.context(
            db, team_name, season, target_external_match_id,
        )
        query = db.query(Match).filter(
            Match.status == "completed",
            Match.external_source.in_(self.EVIDENCE_SOURCES),
        )
        if season:
            query = query.filter(Match.football_season == season)
        matches = [
            match for match in query.all()
            if self.matches_scope(
                match, team_name, season, cutoff, competition_scope,
                competition, official_only, friendlies_only,
            )
        ]
        by_id = {match.id: match for match in matches}
        rows = []
        if by_id:
            rows = [
                (lineup, by_id[lineup.match_id])
                for lineup in db.query(MatchTeamLineup).filter(
                    MatchTeamLineup.match_id.in_(by_id),
                    MatchTeamLineup.confirmed.is_(True),
                    MatchTeamLineup.source.in_(self.EVIDENCE_SOURCES),
                ).all()
                if same_squad(lineup.team_name, team_name)
            ]
        # Multiple providers must not count the same fixture twice.
        rows.sort(key=lambda row: (
            self._date(row[1]), row[0].source == "api_football",
        ), reverse=True)
        unique = {}
        for lineup, match in rows:
            unique.setdefault(self.fixture_key(match), (lineup, match))
        return list(unique.values()), matches, target, season, cutoff

    def predict(
        self, team_name, season=None, limit=8, supported=None,
        competition_scope="club", competition=None, official_only=False,
        friendlies_only=False, target_external_match_id=None,
    ):
        db = SessionLocal()
        try:
            rows, matches, target, season, cutoff = self.observations(
                db, team_name, season, competition_scope, competition,
                official_only, friendlies_only, target_external_match_id,
            )
        except ProgrammingError:
            db.rollback()
            rows, matches, target = [], [], None
            cutoff = date.today() + timedelta(days=1)
        finally:
            db.close()

        usable = [
            (lineup, match) for lineup, match in rows
            if lineup.formation and (
                not supported or self.formation_family(lineup.formation) in supported
            )
        ]
        scores = defaultdict(float)
        history = []
        for index, (lineup, match) in enumerate(usable[:limit]):
            family = self.formation_family(lineup.formation)
            weight = (0.72 ** index) * (0.8 if match.is_friendly else 1.0)
            scores[family] += weight
            history.append({
                "formation": family, "observed_formation": lineup.formation,
                "family_mapping": (
                    "3-1-4-2 grouped with 3-5-2: three defenders, five midfielders, two forwards"
                    if family != lineup.formation and family == "3-5-2" else None
                ),
                "date": match.date, "competition": match.competition, "match_id":match.id, "source":lineup.source,
                "weight": round(weight, 3),
            })

        total = sum(scores.values())
        chosen = history[0]["formation"] if history else None
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        latest = self._date(usable[0][1]) if usable else None
        reference = min(date.today(), cutoff)
        agreement = round(scores[chosen] / total * 100, 1) if total else 0.0
        return {
            "team": team_name, "formation": chosen,
            "status": "historical_evidence" if ranked else "insufficient_data",
            "formation_is_fallback": not bool(ranked),
            "forecast_confidence": None if ranked else 0.0,
            # Compatibility field: describes historical agreement, not forecast certainty.
            "confidence": agreement, "historical_agreement": agreement,
            "confidence_kind": "historical_agreement",
            "alternatives": [
                {"formation": shape, "probability": round(score / total * 100, 1)}
                for shape, score in ranked if shape != chosen
            ],
            "sample_size": len(history), "history": history,
            "coverage": {
                "matches_with_formation": len(usable),
                "eligible_matches": len({self.fixture_key(match) for match in matches}),
            },
            "latest_observation_date": latest.isoformat() if latest else None,
            "evidence_age_days": (reference - latest).days if latest else None,
            "cutoff_date_exclusive": cutoff.isoformat(), "season": season,
            "selection_reason": "latest_observed_lineup" if ranked else "no_formation_evidence",
            "explanation": (
                "Accordo tra moduli storici osservati; non misura la certezza della prossima formazione."
                if ranked else "Nessun modulo confermato nel periodo e nei filtri richiesti."
            ),
        }

    def recent_roles(self, team_name, **kwargs):
        # Use the same filtered, deduplicated fixtures as formation selection.
        from app.services.recent_tactical_role_service import RecentTacticalRoleService
        db = SessionLocal()
        try:
            rows, _, _, _, _ = self.observations(db, team_name, **kwargs)
        finally:
            db.close()
        counts = defaultdict(lambda: defaultdict(int))
        for lineup, _ in rows[:5]:
            # The 3-1-4-2 family mapping does not imply the same lineup order.
            roles = RecentTacticalRoleService.FORMATION_ROLES.get(lineup.formation)
            players = [
                item for item in (lineup.raw_data or {}).get("players", [])
                if not item.get("substitute")
            ]
            if not roles or len(players) != 11:
                continue
            for item, role in zip(players, roles):
                name = (item.get("player") or {}).get("name")
                if name:
                    counts[RecentTacticalRoleService.normalize_name(name)][role] += 1
        return {
            name: {
                "recent_tactical_position": max(roles, key=roles.get),
                "recent_tactical_counts": dict(roles),
                "recent_tactical_sample": sum(roles.values()),
            }
            for name, roles in counts.items() if max(roles.values()) >= 4
        }

    @staticmethod
    def fixture_key(match):
        return (
            FormationHistoryService._date(match), canonical_team_name(match.home_team),
            canonical_team_name(match.away_team), match.competition_scope,
            (match.competition or "").casefold(),
        )

    @staticmethod
    def _date(match):
        value = getattr(match, "kickoff_at", None)
        if value:
            try:
                return date.fromisoformat(value[:10])
            except (TypeError, ValueError):
                pass
        return parse_diretta_date(match.date)

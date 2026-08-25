from app.collectors.legaseriea.disciplinary_collector import (
    DisciplinaryCollector,
)
from app.database.connection import SessionLocal
from app.database.models import (
    Match,
    Player,
    PlayerSuspension,
    Team,
)
from app.database.repositories import (
    PlayerAvailabilityRepository,
)
from app.services.tactical_role_service import (
    TacticalRoleService,
)


class DisciplinaryService:

    def collect(self, article_url=None):
        data = DisciplinaryCollector().collect(
            article_url
        )
        db = SessionLocal()
        try:
            inserted = 0
            updated = 0
            events = 0
            unmatched = []
            pending_fixtures = []

            for sanction in data["suspensions"]:
                player = self._resolve_player(
                    db,
                    sanction.team_name,
                    sanction.player_name,
                )
                if player is None:
                    unmatched.append({
                        "player": sanction.player_name,
                        "team": sanction.team_name,
                    })
                    continue

                stored = (
                    db.query(PlayerSuspension)
                    .filter(
                        PlayerSuspension.player_id
                        == player.id,
                        PlayerSuspension.source_url
                        == data["article_url"],
                    )
                    .first()
                )
                if stored is None:
                    stored = PlayerSuspension(
                        player_id=player.id,
                        source_url=data["article_url"],
                    )
                    db.add(stored)
                    inserted += 1
                else:
                    updated += 1
                stored.source = "lega_serie_a"
                stored.season = data["season"]
                stored.source_matchday = data["matchday"]
                stored.matches_total = sanction.matches
                stored.decision_date = data[
                    "published_date"
                ]
                db.flush()

                fixtures = self._next_fixtures(
                    db,
                    sanction.team_name,
                    data["season"],
                    data["published_date"],
                    sanction.matches,
                )
                if len(fixtures) < sanction.matches:
                    pending_fixtures.append(player.name)

                repository = PlayerAvailabilityRepository(
                    db
                )
                for fixture in fixtures:
                    fixture_date = (
                        fixture.kickoff_at[:10]
                        if fixture.kickoff_at
                        else fixture.date
                    )
                    repository.save(
                        player_id=player.id,
                        status="suspended",
                        start_date=fixture_date,
                        end_date=fixture_date,
                        reason=(
                            "Giudice Sportivo "
                            f"{data['matchday']}ª giornata · "
                            f"{data['article_url']}"
                        )[:250],
                        source="lega_serie_a",
                    )
                    events += 1

            db.commit()
            return {
                **data,
                "inserted": inserted,
                "updated": updated,
                "availability_events": events,
                "unmatched": unmatched,
                "pending_fixtures": sorted(
                    set(pending_fixtures)
                ),
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def find(self, team_name=None, season=None):
        db = SessionLocal()
        try:
            query = (
                db.query(PlayerSuspension, Player, Team)
                .join(
                    Player,
                    Player.id
                    == PlayerSuspension.player_id,
                )
                .join(Team, Team.id == Player.team_id)
            )
            if team_name:
                query = query.filter(
                    Team.name.ilike(f"%{team_name}%")
                )
            if season:
                query = query.filter(
                    PlayerSuspension.season == season
                )
            return [
                {
                    "player": player.name,
                    "team": team.name,
                    "season": sanction.season,
                    "matchday": sanction.source_matchday,
                    "matches": sanction.matches_total,
                    "decision_date": sanction.decision_date,
                    "source_url": sanction.source_url,
                }
                for sanction, player, team in (
                    query.order_by(
                        PlayerSuspension.decision_date.desc()
                    ).all()
                )
            ]
        finally:
            db.close()

    @staticmethod
    def _resolve_player(db, team_name, player_name):
        teams = (
            db.query(Team)
            .filter(Team.name.ilike(f"%{team_name}%"))
            .all()
        )
        candidates = []
        for team in teams:
            candidates.extend(
                db.query(Player)
                .filter(
                    Player.team_id == team.id,
                    Player.status == "ACTIVE",
                )
                .all()
            )
        matches = [
            player
            for player in candidates
            if TacticalRoleService._same_name(
                player.name,
                player_name,
            )
        ]
        return matches[0] if len(matches) == 1 else None

    @staticmethod
    def _next_fixtures(
        db,
        team_name,
        season,
        decision_date,
        limit,
    ):
        rows = (
            db.query(Match)
            .filter(
                Match.status == "scheduled",
                Match.competition_scope == "club",
                Match.competition_type == "official",
                Match.football_season == season,
            )
            .all()
        )
        selected = [
            match
            for match in rows
            if (
                (match.kickoff_at or match.date or "")[:10]
                > decision_date
                and team_name.casefold()
                in {
                    (match.home_team or "").casefold(),
                    (match.away_team or "").casefold(),
                }
            )
        ]
        selected.sort(
            key=lambda match: (
                match.kickoff_at or match.date or ""
            )
        )
        return selected[:limit]

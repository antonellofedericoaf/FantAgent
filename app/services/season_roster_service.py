from app.core.data_sources import ADVANCED_SOURCES
from datetime import datetime
from sqlalchemy import text

from app.database.connection import SessionLocal
from app.database.models import (
    Appearance, Match, MatchTeamLineup, Player,
    PlayerExternalIdentity, Team,
)
from app.normalization.season import parse_diretta_date
from app.normalization.team_names import same_team


class SeasonRosterService:

    POSITION_MAP = {
        "G": "goalkeeper",
        "D": "defender",
        "M": "midfielder",
        "F": "forward",
    }

    def sync(self, team_name, season):
        db = SessionLocal()
        try:
            team = db.query(Team).filter(
                Team.name.ilike(team_name)
            ).first()
            if team is None:
                return {"players": 0, "created": 0}

            rows = (
                db.query(MatchTeamLineup, Match)
                .join(Match, Match.id == MatchTeamLineup.match_id)
                .filter(
                    Match.football_season == season,
                    MatchTeamLineup.source.in_(ADVANCED_SOURCES),
                )
                .all()
            )
            rows = [
                row for row in rows
                if same_team(row[0].team_name, team_name)
            ]
            observed = {}
            created = 0
            for lineup, match in rows:
                source = lineup.source
                for item in ((lineup.raw_data or {}).get("players") or []):
                    raw_player = item.get("player") or {}
                    external_id = raw_player.get("id")
                    name = (raw_player.get("name") or "").strip()
                    if not external_id or not name:
                        continue
                    external_id = str(external_id)
                    identity = db.query(PlayerExternalIdentity).filter(
                        PlayerExternalIdentity.source == source,
                        PlayerExternalIdentity.external_id == external_id,
                    ).first()
                    player = (
                        db.get(Player, identity.player_id)
                        if identity else None
                    )
                    if player is None:
                        player = db.query(Player).filter(
                            Player.external_source == source,
                            Player.external_id == external_id,
                        ).first()
                    if player is None:
                        player = Player(
                            name=name,
                            position=self.POSITION_MAP.get(
                                item.get("position")
                                or raw_player.get("position")
                            ),
                            team_id=team.id,
                            status="INACTIVE",
                            external_source=source,
                            external_id=external_id,
                        )
                        db.add(player)
                        db.flush()
                        created += 1
                    if identity is None:
                        db.add(PlayerExternalIdentity(
                            player_id=player.id,
                            source=source,
                            external_id=external_id,
                        ))

                    stats = item.get("statistics") or {}
                    starter = not bool(item.get("substitute"))
                    minutes = stats.get("minutesPlayed")
                    played = starter or bool(minutes)
                    appearance = db.query(Appearance).filter(
                        Appearance.match_id == match.id,
                        Appearance.player_id == player.id,
                        Appearance.source == source,
                    ).first()
                    if appearance is None:
                        appearance = Appearance(
                            match_id=match.id,
                            player_id=player.id,
                            source=source,
                        )
                        db.add(appearance)
                    appearance.starter = starter
                    appearance.played = played
                    appearance.on_bench = not starter and not played
                    appearance.minutes = minutes or 0
                    appearance.goals = stats.get("goals", 0)
                    appearance.assists = stats.get("goalAssist", 0)
                    appearance.rating = stats.get("rating")

                    day = parse_diretta_date(match.date)
                    entry = observed.setdefault(player.id, {
                        "dates": [], "appearances": 0, "starts": 0,
                    })
                    if day:
                        entry["dates"].append(day)
                    entry["appearances"] += int(played)
                    entry["starts"] += int(starter)

            db.flush()
            for player_id, values in observed.items():
                dates = values["dates"]
                db.execute(text("""
                    INSERT INTO player_team_seasons (
                        player_id, team_id, season, source,
                        first_seen_on, last_seen_on,
                        appearances, starts, confidence, updated_at
                    ) VALUES (
                        :player_id, :team_id, :season, :source,
                        :first_seen, :last_seen,
                        :appearances, :starts, 'observed', CURRENT_TIMESTAMP
                    )
                    ON CONFLICT (player_id, team_id, season)
                    DO UPDATE SET
                        first_seen_on = EXCLUDED.first_seen_on,
                        last_seen_on = EXCLUDED.last_seen_on,
                        appearances = EXCLUDED.appearances,
                        starts = EXCLUDED.starts,
                        source = EXCLUDED.source,
                        confidence = EXCLUDED.confidence,
                        updated_at = CURRENT_TIMESTAMP
                """), {
                    "player_id": player_id,
                    "team_id": team.id,
                    "season": season,
                    "source": "mixed_advanced",
                    "first_seen": min(dates) if dates else None,
                    "last_seen": max(dates) if dates else None,
                    "appearances": values["appearances"],
                    "starts": values["starts"],
                })
            db.commit()
            return {"players": len(observed), "created": created}
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

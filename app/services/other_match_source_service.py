from app.normalization.player_names import TRANSLITERATION
from datetime import datetime

from sqlalchemy import func, or_

from app.database.connection import SessionLocal
from app.database.models import Appearance, Match, OtherMatchSource
from app.normalization.team_names import canonical_team_name


def source_team_key(value):
    tokens = canonical_team_name(value).split()
    youth = {"b", "u19", "u20", "u21", "u23", "primavera"}
    if youth.intersection(tokens):
        tokens = [token for token in tokens if token not in youth and len(token) != 6]
        tokens.append("youth")
    return " ".join(tokens)


class OtherMatchSourceService:

    STATUSES = {"draft", "verified", "rejected"}

    def list(self, team, season):
        db = SessionLocal()
        try:
            raw_matches = (
                db.query(
                    Match,
                    func.count(func.distinct(Appearance.player_id)),
                )
                .outerjoin(Appearance, Appearance.match_id == Match.id)
                .filter(
                    Match.football_season == season,
                    Match.is_friendly.is_(True),
                    or_(
                        Match.home_team.ilike(f"{team}%"),
                        Match.away_team.ilike(f"{team}%"),
                    ),
                )
                .group_by(Match.id)
                .order_by(Match.date.desc(), Match.id.desc())
                .all()
            )
            grouped = {}
            aliases = {}
            for match, appearance_count in raw_matches:
                key = (
                    match.date,
                    source_team_key(match.home_team),
                    source_team_key(match.away_team),
                    match.home_score,
                    match.away_score,
                )
                current = grouped.get(key)
                if current is None or appearance_count > current[1]:
                    grouped[key] = (match, appearance_count)
                aliases.setdefault(key, []).append(match.id)
            matches = sorted(
                grouped.values(),
                key=lambda item: (item[0].date or "", item[0].id),
                reverse=True,
            )
            match_ids = [
                match_id
                for values in aliases.values()
                for match_id in values
            ]
            sources = (
                db.query(OtherMatchSource)
                .filter(OtherMatchSource.match_id.in_(match_ids))
                .order_by(
                    OtherMatchSource.updated_at.desc(),
                    OtherMatchSource.id.desc(),
                )
                .all()
                if match_ids else []
            )
            source_by_match = {}
            for source in sources:
                source_by_match.setdefault(source.match_id, []).append(
                    self._source_row(source)
                )
            rows = []
            for match, appearance_count in matches:
                key = (
                    match.date,
                    source_team_key(match.home_team),
                    source_team_key(match.away_team),
                    match.home_score,
                    match.away_score,
                )
                merged_sources = [
                    source
                    for match_id in aliases[key]
                    for source in source_by_match.get(match_id, [])
                ]
                rows.append({
                    "match_id": match.id,
                    "date": match.date,
                    "home_team": match.home_team,
                    "away_team": match.away_team,
                    "score": self._score(match),
                    "competition": match.competition,
                    "appearance_count": appearance_count,
                    "needs_data": appearance_count < 11,
                    "sources": merged_sources,
                })
            return rows
        finally:
            db.close()

    def save(self, payload):
        status = payload.get("verification_status") or "draft"
        if status not in self.STATUSES:
            raise ValueError("Stato di verifica non valido.")
        source_url = (payload.get("source_url") or "").strip()
        source_name = (payload.get("source_name") or "").strip()
        if not source_url or not source_name:
            raise ValueError("Fonte e URL sono obbligatori.")
        confidence = payload.get("confidence")
        if confidence is not None and not 0 <= confidence <= 100:
            raise ValueError("Affidabilita: usa un valore tra 0 e 100.")
        db = SessionLocal()
        try:
            match = db.query(Match).filter(
                Match.id == payload.get("match_id")
            ).first()
            if match is None:
                raise ValueError("Partita non trovata.")
            row = (
                db.query(OtherMatchSource)
                .filter(
                    OtherMatchSource.match_id == match.id,
                    OtherMatchSource.source_url == source_url,
                )
                .first()
            )
            if row is None:
                row = OtherMatchSource(
                    match_id=match.id,
                    source_url=source_url,
                    source_name=source_name,
                )
                db.add(row)
            row.source_name = source_name
            row.source_title = payload.get("source_title")
            row.evidence_text = payload.get("evidence_text")
            row.extracted_data = payload.get("extracted_data") or {}
            row.confidence = confidence
            row.verification_status = status
            row.notes = payload.get("notes")
            row.updated_at = datetime.utcnow()
            db.commit()
            db.refresh(row)
            return self._source_row(row)
        finally:
            db.close()

    @staticmethod
    def _score(match):
        if match.home_score is None or match.away_score is None:
            return "-"
        return f"{match.home_score}-{match.away_score}"

    @staticmethod
    def _source_row(row):
        return {
            "id": row.id,
            "match_id": row.match_id,
            "source_name": row.source_name,
            "source_url": row.source_url,
            "source_title": row.source_title,
            "evidence_text": row.evidence_text,
            "extracted_data": row.extracted_data or {},
            "confidence": row.confidence,
            "verification_status": row.verification_status,
            "notes": row.notes,
            "comparison_data": row.comparison_data or {},
            "promoted_at": (
                row.promoted_at.isoformat()
                if row.promoted_at else None
            ),
            "promotion_result": row.promotion_result,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }

    def save_comparison(self, match_id, source_ids, comparison):
        if not source_ids:
            return
        db = SessionLocal()
        try:
            rows = db.query(OtherMatchSource).filter(
                OtherMatchSource.match_id == match_id,
                OtherMatchSource.id.in_(source_ids),
            ).all()
            for row in rows:
                row.comparison_data = comparison
                row.updated_at = datetime.utcnow()
            db.commit()
        finally:
            db.close()

    def promote(self, source_id):
        from app.database.models import Appearance, Player, Team
        from app.normalization.team_names import same_team

        from app.services.other_source_discovery_service import (
            OtherSourceDiscoveryService,
        )

        OtherSourceDiscoveryService().reextract(source_id)
        db = SessionLocal()
        try:
            source = db.get(OtherMatchSource, source_id)
            if source is None:
                raise ValueError("Fonte non trovata.")
            if source.verification_status != "verified":
                raise ValueError(
                    "La fonte deve essere verificata prima della promozione."
                )
            validation = (
                (source.extracted_data or {})
                .get("match_validation", {})
            )
            if not validation.get("score_match", False):
                raise ValueError(
                    "Fonte incompatibile: il risultato riportato "
                    "non corrisponde alla partita selezionata."
                )
            if validation.get("date_match") is False:
                raise ValueError(
                    "Fonte incompatibile: la data riportata "
                    "non corrisponde alla partita selezionata."
                )
            teams_data = (source.extracted_data or {}).get("teams") or {}
            if not teams_data:
                raise ValueError(
                    "Mancano i dati strutturati teams/players."
                )
            match = db.get(Match, source.match_id)
            saved = 0
            skipped = []
            for team_name, team_data in teams_data.items():
                team = next(
                    (
                        row for row in db.query(Team).all()
                        if same_team(row.name, team_name)
                    ),
                    None,
                )
                if team is None:
                    skipped.append(f"Squadra non riconosciuta: {team_name}")
                    continue
                roster = db.query(Player).filter(
                    Player.team_id == team.id
                ).all()
                for item in (team_data or {}).get("players", []):
                    player = self._resolve_player(
                        roster, item.get("name")
                    )
                    if player is None:
                        skipped.append(
                            f"Giocatore non riconosciuto: "
                            f"{item.get('name')}"
                        )
                        continue
                    existing = db.query(Appearance).filter(
                        Appearance.match_id == match.id,
                        Appearance.player_id == player.id,
                    ).all()
                    authoritative = [
                        row for row in existing
                        if row.source in {"diretta", "api_football"}
                        and (row.played or (row.minutes or 0) > 0)
                    ]
                    if authoritative:
                        skipped.append(
                            f"{player.name}: gia presente da fonte primaria"
                        )
                        continue
                    row = next(
                        (
                            appearance for appearance in existing
                            if appearance.source == "other_verified"
                        ),
                        None,
                    )
                    if row is None:
                        row = Appearance(
                            match_id=match.id,
                            player_id=player.id,
                            source="other_verified",
                        )
                        db.add(row)
                    row.starter = bool(item.get("starter"))
                    row.minutes = int(item.get("minutes") or 0)
                    row.played = bool(
                        item.get("played", True)
                        or row.minutes > 0
                    )
                    row.goals = int(item.get("goals") or 0)
                    row.assists = int(item.get("assists") or 0)
                    row.on_bench = bool(item.get("on_bench", False))
                    row.substituted_in_minute = item.get("in_minute")
                    row.substituted_out_minute = item.get("out_minute")
                    saved += 1
            if not saved:
                raise ValueError(
                    "Nessuna presenza promossa. Controlla nomi e struttura."
                )
            result = {"appearances_saved": saved, "skipped": skipped}
            source.promoted_at = datetime.utcnow()
            source.promotion_result = result
            db.commit()
            return result
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def aggregate(self, team, season):
        from app.database.models import Appearance, Player, Team

        db = SessionLocal()
        try:
            rows = (
                db.query(Player, Team, Appearance)
                .join(Team, Team.id == Player.team_id)
                .join(Appearance, Appearance.player_id == Player.id)
                .join(Match, Match.id == Appearance.match_id)
                .filter(
                    Team.name == team,
                    Match.football_season == season,
                    Appearance.source == "other_verified",
                    Appearance.played.is_(True),
                )
                .all()
            )
            grouped = {}
            for player, team_row, appearance in rows:
                row = grouped.setdefault(player.id, {
                    "player_id": player.id,
                    "player": player.name,
                    "team": team_row.name,
                    "position": player.position,
                    "appearances": 0,
                    "starts": 0,
                    "minutes": 0,
                    "goals": 0,
                    "assists": 0,
                })
                row["appearances"] += 1
                row["starts"] += int(bool(appearance.starter))
                row["minutes"] += appearance.minutes or 0
                row["goals"] += appearance.goals or 0
                row["assists"] += appearance.assists or 0
            return sorted(
                grouped.values(),
                key=lambda row: (
                    -row["appearances"],
                    -row["minutes"],
                    row["player"],
                ),
            )
        finally:
            db.close()

    @staticmethod
    def _resolve_player(roster, name):
        import unicodedata

        def key(value):
            import re

            normalized = unicodedata.normalize(
                "NFKD", (value or "").translate(TRANSLITERATION).casefold()
            )
            plain = "".join(
                char for char in normalized
                if not unicodedata.combining(char)
            )
            return "".join(sorted(re.findall(r"[a-z0-9]+", plain)))

        requested = key(name)
        exact = [player for player in roster if key(player.name) == requested]
        if len(exact) == 1:
            return exact[0]
        surname = requested.split()[-1] if requested else ""
        partial = [
            player for player in roster
            if requested and (
                requested in key(player.name)
                or key(player.name) in requested
            )
        ]
        return partial[0] if len(partial) == 1 else None

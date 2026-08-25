from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import text

from app.database.connection import SessionLocal
from app.services.fantacalcio_squad_service_v13 import (
    FantacalcioStrategicSquadService,
)


class SavedFantasySquadService:

    def __init__(self, squad_service=None):
        self.squad_service = (
            squad_service or FantacalcioStrategicSquadService()
        )

    def list(self, season=None):
        db = SessionLocal()
        try:
            rows = db.execute(text("""
                SELECT s.id, s.league_name, s.team_name, s.season,
                       s.initial_budget, s.cash_credits,
                       s.created_at, s.updated_at,
                       COUNT(m.id) FILTER (WHERE m.removed_at IS NULL)
                           AS player_count
                FROM fantasy_saved_squads s
                LEFT JOIN fantasy_saved_squad_members m
                  ON m.squad_id = s.id
                WHERE (:season IS NULL OR s.season = :season)
                GROUP BY s.id
                ORDER BY s.league_name, s.team_name
            """), {"season": season}).mappings().all()
            return [self._serialize(dict(row)) for row in rows]
        finally:
            db.close()

    def get(self, squad_id):
        db = SessionLocal()
        try:
            squad = self._squad_row(db, squad_id)
            members = db.execute(text("""
                SELECT external_player_id, player_name, classic_role,
                       acquisition_price, added_at
                FROM fantasy_saved_squad_members
                WHERE squad_id = :squad_id AND removed_at IS NULL
                ORDER BY classic_role, player_name
            """), {"squad_id": squad_id}).mappings().all()
            moves = db.execute(text("""
                SELECT outgoing_external_player_id, outgoing_player_name,
                       outgoing_price, incoming_external_player_id,
                       incoming_player_name, incoming_price, role, created_at
                FROM fantasy_saved_squad_moves
                WHERE squad_id = :squad_id
                ORDER BY created_at DESC, id DESC
                LIMIT 200
            """), {"squad_id": squad_id}).mappings().all()
        finally:
            db.close()

        pool = self.squad_service.pool(squad["season"])
        current = {row["external_player_id"]: row for row in pool}
        enriched = []
        for raw in members:
            member = dict(raw)
            latest = current.get(member["external_player_id"])
            enriched.append({
                **member,
                "current_price": (
                    latest.get("classic_current") if latest else None
                ),
                "price_change": (
                    latest["classic_current"] - member["acquisition_price"]
                    if latest else None
                ),
                "available_in_latest_list": latest is not None,
                "player": latest,
            })
        current_cost = sum(
            row["current_price"] or 0 for row in enriched
        )
        return {
            **self._serialize(dict(squad)),
            "players": enriched,
            "external_player_ids": [
                row["external_player_id"] for row in enriched
            ],
            "current_cost": current_cost,
            "cash_credits": squad["cash_credits"],
            "market_budget": current_cost + squad["cash_credits"],
            "remaining_budget": squad["cash_credits"],
            "over_budget": False,
            "moves": [self._serialize(dict(row)) for row in moves],
        }

    def create(
        self, league_name, team_name, season, initial_budget,
        external_player_ids,
    ):
        league_name = self._required(league_name, "Nome lega")
        team_name = self._required(team_name, "Nome squadra")
        budget = self._budget(initial_budget)
        selected = self._validate_roster(
            season, external_player_ids, budget,
        )
        db = SessionLocal()
        try:
            acquisition_cost = sum(
                row["classic_current"] for row in selected
            )
            squad_id = db.execute(text("""
                INSERT INTO fantasy_saved_squads
                    (league_name, team_name, season, initial_budget,
                     cash_credits)
                VALUES (:league_name, :team_name, :season, :budget, :cash)
                RETURNING id
            """), {
                "league_name": league_name,
                "team_name": team_name,
                "season": season,
                "budget": budget,
                "cash": budget - acquisition_cost,
            }).scalar_one()
            self._insert_members(db, squad_id, selected, now=datetime.now(timezone.utc))
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
        return self.get(squad_id)

    def update(
        self, squad_id, external_player_ids,
        league_name=None, team_name=None,
    ):
        squad = self.get(squad_id)
        selected = self._validate_roster(
            squad["season"], external_player_ids,
            squad["market_budget"],
        )
        selected_cost = sum(
            row["classic_current"] for row in selected
        )
        new_cash_credits = squad["market_budget"] - selected_cost
        selected_by_id = {
            row["external_player_id"]: row for row in selected
        }
        db = SessionLocal()
        try:
            old_rows = db.execute(text("""
                SELECT id, external_player_id, player_name, classic_role,
                       acquisition_price
                FROM fantasy_saved_squad_members
                WHERE squad_id = :squad_id AND removed_at IS NULL
            """), {"squad_id": squad_id}).mappings().all()
            old_by_id = {
                row["external_player_id"]: dict(row) for row in old_rows
            }
            removed = [
                row for player_id, row in old_by_id.items()
                if player_id not in selected_by_id
            ]
            added = [
                row for player_id, row in selected_by_id.items()
                if player_id not in old_by_id
            ]
            now = datetime.now(timezone.utc)
            if removed:
                db.execute(text("""
                    UPDATE fantasy_saved_squad_members
                    SET removed_at = :now
                    WHERE squad_id = :squad_id
                      AND removed_at IS NULL
                      AND external_player_id = ANY(:player_ids)
                """), {
                    "now": now,
                    "squad_id": squad_id,
                    "player_ids": [
                        row["external_player_id"] for row in removed
                    ],
                })
            self._insert_members(db, squad_id, added, now=now)
            self._save_moves(db, squad_id, removed, added, now)
            db.execute(text("""
                UPDATE fantasy_saved_squads
                SET league_name = COALESCE(:league_name, league_name),
                    team_name = COALESCE(:team_name, team_name),
                    cash_credits = :cash_credits,
                    updated_at = :now
                WHERE id = :squad_id
            """), {
                "league_name": (
                    self._required(league_name, "Nome lega")
                    if league_name is not None else None
                ),
                "team_name": (
                    self._required(team_name, "Nome squadra")
                    if team_name is not None else None
                ),
                "cash_credits": new_cash_credits,
                "now": now,
                "squad_id": squad_id,
            })
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
        return self.get(squad_id)

    def delete(self, squad_id):
        db = SessionLocal()
        try:
            deleted = db.execute(text("""
                DELETE FROM fantasy_saved_squads
                WHERE id = :squad_id RETURNING id
            """), {"squad_id": squad_id}).scalar()
            if deleted is None:
                raise ValueError("Rosa salvata non trovata.")
            db.commit()
            return {"deleted": True, "id": deleted}
        finally:
            db.close()

    def evaluate(self, squad_id):
        squad = self.get(squad_id)
        result = self.squad_service.evaluate(
            squad["season"], squad["external_player_ids"],
            squad["market_budget"],
        )
        return {"saved_squad": squad, **result}

    def target_suggestions(self, squad_id, target_player_ids):
        squad = self.get(squad_id)
        result = self.squad_service.target_suggestions(
            squad["season"], squad["external_player_ids"],
            squad["market_budget"], target_player_ids,
        )
        return {"saved_squad": squad, **result}

    def _validate_roster(self, season, identifiers, budget):
        ids = list(dict.fromkeys(int(value) for value in identifiers))
        pool = self.squad_service.pool(season)
        by_id = {row["external_player_id"]: row for row in pool}
        unknown = [value for value in ids if value not in by_id]
        if unknown:
            raise ValueError(
                "Calciatori non presenti nell'ultimo listone: "
                + ", ".join(map(str, unknown))
            )
        selected = [by_id[value] for value in ids]
        limits = self.squad_service.ROLE_LIMITS
        counts = Counter(row["classic_role"] for row in selected)
        if len(selected) != sum(limits.values()) or any(
            counts[role] != required
            for role, required in limits.items()
        ):
            details = ", ".join(
                f"{role.upper()} {counts[role]}/{required}"
                for role, required in limits.items()
            )
            raise ValueError("La rosa deve essere completa: " + details)
        cost = sum(row["classic_current"] for row in selected)
        if cost > budget:
            raise ValueError(
                f"La rosa costa {cost}, oltre il budget iniziale di {budget}."
            )
        return selected

    @staticmethod
    def _insert_members(db, squad_id, players, now=None):
        for player in players:
            db.execute(text("""
                INSERT INTO fantasy_saved_squad_members
                    (squad_id, external_player_id, player_name,
                     classic_role, acquisition_price, added_at)
                VALUES (:squad_id, :external_player_id, :player_name,
                        :classic_role, :price, COALESCE(:now, NOW()))
            """), {
                "squad_id": squad_id,
                "external_player_id": player["external_player_id"],
                "player_name": player["player_name"],
                "classic_role": player["classic_role"],
                "price": player["classic_current"],
                "now": now,
            })

    @staticmethod
    def _save_moves(db, squad_id, removed, added, now):
        removed_by_role = {}
        added_by_role = {}
        for row in removed:
            removed_by_role.setdefault(row["classic_role"], []).append(row)
        for row in added:
            added_by_role.setdefault(row["classic_role"], []).append(row)
        for role in sorted(set(removed_by_role) | set(added_by_role)):
            outs = removed_by_role.get(role, [])
            ins = added_by_role.get(role, [])
            for index in range(max(len(outs), len(ins))):
                outgoing = outs[index] if index < len(outs) else None
                incoming = ins[index] if index < len(ins) else None
                db.execute(text("""
                    INSERT INTO fantasy_saved_squad_moves (
                        squad_id, outgoing_external_player_id,
                        outgoing_player_name, outgoing_price,
                        incoming_external_player_id, incoming_player_name,
                        incoming_price, role, created_at
                    ) VALUES (
                        :squad_id, :out_id, :out_name, :out_price,
                        :in_id, :in_name, :in_price, :role, :now
                    )
                """), {
                    "squad_id": squad_id,
                    "out_id": outgoing and outgoing["external_player_id"],
                    "out_name": outgoing and outgoing["player_name"],
                    "out_price": outgoing and outgoing["acquisition_price"],
                    "in_id": incoming and incoming["external_player_id"],
                    "in_name": incoming and incoming["player_name"],
                    "in_price": incoming and incoming["classic_current"],
                    "role": role,
                    "now": now,
                })

    @staticmethod
    def _squad_row(db, squad_id):
        row = db.execute(text("""
            SELECT id, league_name, team_name, season, initial_budget,
                   cash_credits, created_at, updated_at
            FROM fantasy_saved_squads WHERE id = :squad_id
        """), {"squad_id": squad_id}).mappings().first()
        if row is None:
            raise ValueError("Rosa salvata non trovata.")
        return dict(row)

    @staticmethod
    def _required(value, label):
        result = " ".join(str(value or "").split())
        if not result:
            raise ValueError(f"{label} obbligatorio.")
        return result

    @staticmethod
    def _budget(value):
        try:
            budget = int(value)
        except (TypeError, ValueError) as error:
            raise ValueError("Budget iniziale non valido.") from error
        if budget <= 0:
            raise ValueError("Budget iniziale non valido.")
        return budget

    @staticmethod
    def _serialize(value):
        return {
            key: item.isoformat() if hasattr(item, "isoformat") else item
            for key, item in value.items()
        }

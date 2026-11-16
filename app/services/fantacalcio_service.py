import json
import math
import re
import unicodedata
from collections import defaultdict
from datetime import datetime

import requests
from bs4 import BeautifulSoup
from sqlalchemy import text

from app.database.connection import SessionLocal
from app.database.models import Match, Player, Team
from app.normalization.team_names import same_team


class FantacalcioService:

    QUOTATIONS_URL = "https://www.fantacalcio.it/quotazioni-fantacalcio"
    STATS_URL = "https://www.fantacalcio.it/statistiche-serie-a"
    MODEL_VERSION = "fantacalcio_value_v1.0"
    USER_AGENT = (
        "Mozilla/5.0 (compatible; FantAgent/0.3; "
        "+local-personal-analysis)"
    )

    def __init__(self, session=None):
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": self.USER_AGENT})

    def import_quotations(self, season):
        return self._import("quotations", season)

    def import_statistics(self, season):
        return self._import("statistics", season)

    def _import(self, data_type, season):
        url = (
            self.QUOTATIONS_URL
            if data_type == "quotations"
            else self.STATS_URL
        )
        response = self.session.get(url, timeout=45)
        response.raise_for_status()
        rows = (
            self.parse_quotations(response.text)
            if data_type == "quotations"
            else self.parse_statistics(response.text)
        )
        if len(rows) < 100:
            raise ValueError(
                "La pagina Fantacalcio.it non contiene un elenco "
                "completo: import annullato."
            )

        db = SessionLocal()
        try:
            matches = self._match_players(db, rows)
            run_id = db.execute(text("""
                INSERT INTO fantacalcio_import_runs
                    (data_type, season, source_url, row_count, matched_count)
                VALUES
                    (:data_type, :season, :source_url, :row_count, :matched_count)
                RETURNING id
            """), {
                "data_type": data_type,
                "season": season,
                "source_url": url,
                "row_count": len(rows),
                "matched_count": sum(
                    1 for row in rows if matches.get(row["external_player_id"])
                ),
            }).scalar_one()

            statement = (
                self._quotation_insert_sql()
                if data_type == "quotations"
                else self._stat_insert_sql()
            )
            for row in rows:
                row = {
                    **row,
                    "mantra_roles": json.dumps(row["mantra_roles"]),
                }
                db.execute(text(statement), {
                    **row,
                    "run_id": run_id,
                    "player_id": matches.get(row["external_player_id"]),
                })
            db.commit()
            return {
                "run_id": run_id,
                "data_type": data_type,
                "season": season,
                "source_url": url,
                "row_count": len(rows),
                "matched_count": sum(
                    1 for row in rows if matches.get(row["external_player_id"])
                ),
                "unmatched_count": sum(
                    1 for row in rows if not matches.get(row["external_player_id"])
                ),
            }
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def latest(self, data_type, season=None):
        table_name = self._table_name(data_type)
        db = SessionLocal()
        try:
            run = db.execute(text("""
                SELECT id, data_type, season, source_url, captured_at,
                       row_count, matched_count
                FROM fantacalcio_import_runs
                WHERE data_type = :data_type
                  AND (:season IS NULL OR season = :season)
                ORDER BY captured_at DESC, id DESC
                LIMIT 1
            """), {
                "data_type": data_type,
                "season": season,
            }).mappings().first()
            if not run:
                return {"run": None, "rows": []}
            rows = db.execute(text(f"""
                SELECT *
                FROM {table_name}
                WHERE run_id = :run_id
                ORDER BY player_name
            """), {"run_id": run["id"]}).mappings().all()
            return {
                "run": self._serialize(dict(run)),
                "rows": [self._serialize(dict(row)) for row in rows],
            }
        finally:
            db.close()

    def latest_player_quotation(self, player_id, season=None):
        db = SessionLocal()
        try:
            row = db.execute(text("""
                SELECT q.classic_role, q.classic_current, q.captured_at
                FROM fantacalcio_quotation_snapshots q
                JOIN fantacalcio_import_runs r ON r.id = q.run_id
                WHERE q.player_id = :player_id
                  AND (:season IS NULL OR r.season = :season)
                ORDER BY q.captured_at DESC, q.id DESC
                LIMIT 1
            """), {
                "player_id": player_id,
                "season": season,
            }).mappings().first()
            return (
                self._serialize(dict(row))
                if row
                else None
            )
        finally:
            db.close()

    def runs(self, season=None):
        db = SessionLocal()
        try:
            rows = db.execute(text("""
                SELECT id, data_type, season, source_url, captured_at,
                       row_count, matched_count
                FROM fantacalcio_import_runs
                WHERE (:season IS NULL OR season = :season)
                ORDER BY captured_at DESC, id DESC
                LIMIT 100
            """), {"season": season}).mappings().all()
            return [self._serialize(dict(row)) for row in rows]
        finally:
            db.close()

    def deals(self, season, limit=100):
        quotes = self.latest("quotations", season)["rows"]
        stats = self.latest("statistics", season)["rows"]
        stats_by_external = {
            row["external_player_id"]: row for row in stats
        }
        player_ids = {
            row["player_id"] for row in quotes
            if row.get("player_id")
        }
        db = SessionLocal()
        try:
            current_teams = dict(
                db.query(Player.id, Team.name)
                .join(Team, Team.id == Player.team_id)
                .filter(Player.id.in_(player_ids))
                .all()
            )
        finally:
            db.close()
        internal = self._internal_metrics(
            list(player_ids),
            season,
        )
        ranked = []
        for quote in quotes:
            qa = quote.get("classic_current")
            # A quotation can remain published by Fantacalcio.it after a
            # player leaves Serie A or changes team.  If it no longer maps
            # to an active local player, it must not enter the deal ranking.
            player_id = quote.get("player_id")
            current_team = current_teams.get(player_id)
            if (
                not qa
                or qa <= 0
                or not player_id
                or not current_team
                or not self._team_matches(quote, current_team)
            ):
                continue
            fc_stat = stats_by_external.get(
                quote["external_player_id"], {}
            )
            metrics = internal.get(quote.get("player_id"), {})
            assessment = self._assessment(quote, fc_stat, metrics)
            ranked.append({
                **quote,
                "fantacalcio_stats": fc_stat,
                "system_metrics": metrics,
                **assessment,
            })
        ranked.sort(
            key=lambda row: (
                row["deal_score"],
                row["increase_probability"],
            ),
            reverse=True,
        )
        return {
            "season": season,
            "model_version": self.MODEL_VERSION,
            "disclaimer": (
                "Stima orientativa basata sui dati disponibili; "
                "l'algoritmo ufficiale completo non è pubblico."
            ),
            "rows": ranked[:limit],
        }

    def forecast(self, season, external_player_id):
        rows = self.deals(season, limit=10_000)["rows"]
        selected = next(
            (
                row for row in rows
                if row["external_player_id"] == external_player_id
            ),
            None,
        )
        if selected is None:
            raise ValueError("Calciatore non trovato nelle ultime quotazioni.")
        selected["quotation_history"] = self._quotation_history(
            external_player_id, season
        )
        return selected

    def _assessment(self, quote, fc_stat, metrics):
        qa = float(quote.get("classic_current") or 1)
        starts = self._clamp(metrics.get("recent_starter_rate", 0))
        system_rating = metrics.get("average_rating")
        fc_rating = fc_stat.get("average_rating")
        fantasy_average = fc_stat.get("fantasy_average")
        appearances = max(
            metrics.get("appearances", 0),
            fc_stat.get("appearances", 0) or 0,
        )
        rating = system_rating if system_rating else fc_rating
        rating_score = self._clamp(
            ((rating or 5.5) - 5.5) / 1.8
        )
        fantasy_score = self._clamp(
            ((fantasy_average or 5.5) - 5.5) / 2.7
        )
        production = (
            (metrics.get("goals", 0) + metrics.get("assists", 0))
            / max(metrics.get("appearances", 0), 1)
        )
        production_score = self._clamp(production / 0.65)
        sample_score = self._clamp(appearances / 8)
        performance = (
            starts * 0.35
            + rating_score * 0.20
            + fantasy_score * 0.25
            + production_score * 0.15
            + sample_score * 0.05
        )
        price_factor = (10 / (qa + 5)) ** 0.62
        deal_score = round(performance * price_factor * 100, 1)

        role = (quote.get("classic_role") or "").lower()
        role_ceiling = {"p": 14, "d": 18, "c": 24, "a": 34}.get(
            role, 20
        )
        expected_price = max(1, performance * role_ceiling)
        gap = (expected_price - qa) / max(qa, 1)
        played_last = bool(metrics.get("played_last_match"))
        trend_signal = (
            gap * 0.48
            + (starts - 0.5) * 0.22
            + (fantasy_score - 0.35) * 0.20
            + (rating_score - 0.35) * 0.10
        )
        increase_probability = round(
            self._clamp(0.5 + trend_signal) * 100, 1
        )
        decrease_probability = round(
            self._clamp(0.5 - trend_signal) * 100, 1
        )
        if not played_last:
            increase_probability = min(increase_probability, 35.0)

        if increase_probability >= 62:
            forecast = "probabile_aumento"
        elif decrease_probability >= 62:
            forecast = "rischio_diminuzione"
        else:
            forecast = "stabile"

        reasons = []
        reasons.append(
            f"Titolarità recente {round(starts * 100)}%"
        )
        if fantasy_average is not None:
            reasons.append(f"Fantamedia {fantasy_average:.2f}")
        if rating is not None:
            reasons.append(f"Voto medio {rating:.2f}")
        reasons.append(f"QA attuale {int(qa)}")
        if not played_last:
            reasons.append(
                "Non risulta impiegato nell'ultima partita: "
                "l'aumento viene limitato"
            )
        elif gap > 0.2:
            reasons.append(
                "Rendimento stimato superiore al prezzo attuale"
            )
        elif gap < -0.2:
            reasons.append(
                "Prezzo elevato rispetto al rendimento osservato"
            )

        confidence = round(
            self._clamp(appearances / 10) * 100, 1
        )
        return {
            "deal_score": deal_score,
            "performance_score": round(performance * 100, 1),
            "forecast": forecast,
            "increase_probability": increase_probability,
            "decrease_probability": decrease_probability,
            "confidence": confidence,
            "reasons": reasons,
            "recommendation": self._recommendation(
                deal_score, forecast
            ),
        }

    @staticmethod
    def _recommendation(score, forecast):
        if score >= 42 and forecast == "probabile_aumento":
            return "Costa relativamente poco, rende molto e ha potenziale di plusvalenza."
        if score >= 34:
            return "Buon rapporto tra rendimento recente e prezzo."
        if forecast == "rischio_diminuzione":
            return "Prezzo a rischio rispetto al rendimento osservato."
        return "Valore da monitorare: margine non ancora netto."

    def _internal_metrics(self, player_ids, season):
        if not player_ids:
            return {}
        db = SessionLocal()
        try:
            player_teams = dict(
                db.query(Player.id, Team.name)
                .join(Team, Team.id == Player.team_id)
                .filter(Player.id.in_(set(player_ids)))
                .all()
            )
            rows = db.execute(text("""
                SELECT a.player_id, a.match_id, a.played, a.starter,
                       a.minutes, a.goals, a.assists, a.rating,
                       m.kickoff_at
                FROM appearances a
                JOIN matches m ON m.id = a.match_id
                WHERE a.player_id = ANY(:player_ids)
                  AND m.football_season = :season
                ORDER BY a.player_id, m.kickoff_at DESC NULLS LAST,
                         a.id DESC
            """), {
                "player_ids": list(set(player_ids)),
                "season": season,
            }).mappings().all()
            matches = (
                db.query(Match)
                .filter(
                    Match.football_season == season,
                    Match.status.in_(("completed", "finished")),
                )
                .all()
            )
        finally:
            db.close()

        grouped = defaultdict(dict)
        for row in rows:
            grouped[row["player_id"]].setdefault(
                row["match_id"], dict(row)
            )
        result = {}
        for player_id, by_match in grouped.items():
            appearances = list(by_match.values())
            played = [row for row in appearances if row["played"]]
            team_name = player_teams.get(player_id)
            team_matches = [
                match for match in matches
                if team_name and (
                    same_team(match.home_team, team_name)
                    or same_team(match.away_team, team_name)
                )
            ]
            team_matches.sort(
                key=lambda match: match.kickoff_at or "",
                reverse=True,
            )
            recent_matches = team_matches[:5]
            if recent_matches:
                recent = [
                    by_match.get(
                        match.id,
                        {
                            "played": False,
                            "starter": False,
                        },
                    )
                    for match in recent_matches
                ]
            else:
                # Keep compatibility for players without a resolvable
                # current team in the local roster.
                recent = appearances[:5]
            ratings = [
                row["rating"] for row in played
                if row["rating"] is not None
            ]
            result[player_id] = {
                "appearances": len(played),
                "recent_starter_rate": (
                    sum(bool(row["starter"]) for row in recent)
                    / max(len(recent), 1)
                ),
                "played_last_match": bool(
                    recent and recent[0]["played"]
                ),
                "average_rating": (
                    round(sum(ratings) / len(ratings), 2)
                    if ratings else None
                ),
                "minutes": sum(row["minutes"] or 0 for row in played),
                "goals": sum(row["goals"] or 0 for row in played),
                "assists": sum(row["assists"] or 0 for row in played),
            }
        return result

    def _quotation_history(self, external_player_id, season):
        db = SessionLocal()
        try:
            rows = db.execute(text("""
                SELECT q.classic_current, q.classic_fvm, q.captured_at
                FROM fantacalcio_quotation_snapshots q
                JOIN fantacalcio_import_runs r ON r.id = q.run_id
                WHERE q.external_player_id = :external_player_id
                  AND r.season = :season
                ORDER BY q.captured_at
            """), {
                "external_player_id": external_player_id,
                "season": season,
            }).mappings().all()
            return [self._serialize(dict(row)) for row in rows]
        finally:
            db.close()

    @classmethod
    def parse_quotations(cls, html):
        soup = BeautifulSoup(html, "html.parser")
        rows = []
        for item in soup.select("tr.player-row"):
            base = cls._base_row(item)
            if base is None:
                continue
            base.update({
                "classic_initial": cls._integer(cls._cell(item, "c_qi")),
                "classic_current": cls._integer(cls._cell(item, "c_qa")),
                "classic_fvm": cls._integer(cls._cell(item, "c_fvm")),
                "mantra_initial": cls._integer(cls._cell(item, "m_qi")),
                "mantra_current": cls._integer(cls._cell(item, "m_qa")),
                "mantra_fvm": cls._integer(cls._cell(item, "m_fvm")),
            })
            rows.append(base)
        return rows

    @classmethod
    def parse_statistics(cls, html):
        soup = BeautifulSoup(html, "html.parser")
        rows = []
        for item in soup.select("tr.player-row"):
            base = cls._base_row(item)
            if base is None:
                continue
            penalties = cls._penalties(cls._cell(item, "rig"))
            base.update({
                "appearances": cls._integer(cls._cell(item, "pg")),
                "average_rating": cls._number(cls._cell(item, "mv")),
                "fantasy_average": cls._number(cls._cell(item, "mfv")),
                "goals": cls._integer(cls._cell(item, "gol")),
                "goals_conceded": cls._integer(cls._cell(item, "gs")),
                "penalties_scored": penalties[0],
                "penalties_taken": penalties[1],
                "penalties_saved": cls._integer(cls._cell(item, "rp")),
                "assists": cls._integer(cls._cell(item, "ass")),
                "yellow_cards": cls._integer(cls._cell(item, "amm")),
                "red_cards": cls._integer(cls._cell(item, "esp")),
            })
            rows.append(base)
        return rows

    @classmethod
    def _base_row(cls, item):
        link = item.select_one("a.player-link")
        if link is None:
            return None
        href = link.get("href") or ""
        identifier = re.search(r"/(\d+)(?:\?.*)?$", href)
        if not identifier:
            return None
        team_slug = re.search(r"/squadre/([^/]+)/", href)
        classic = item.select_one(".player-role-classic .role")
        mantra = [
            role.get("data-value")
            for role in item.select(".role-mantra")
            if role.get("data-value")
        ]
        return {
            "external_player_id": int(identifier.group(1)),
            "player_name": link.get_text(" ", strip=True),
            "team_code": cls._cell(item, "sq"),
            "team_slug": team_slug.group(1) if team_slug else None,
            "classic_role": (
                classic.get("data-value") if classic else None
            ),
            "mantra_roles": list(dict.fromkeys(mantra)),
        }

    @staticmethod
    def _cell(item, key):
        cell = item.select_one(f'[data-col-key="{key}"]')
        return cell.get_text(" ", strip=True) if cell else None

    @staticmethod
    def _integer(value):
        if value is None or not str(value).strip():
            return None
        match = re.search(r"-?\d+", str(value))
        return int(match.group()) if match else None

    @staticmethod
    def _number(value):
        if value is None or not str(value).strip():
            return None
        try:
            return float(str(value).replace(".", "").replace(",", "."))
        except ValueError:
            return None

    @classmethod
    def _penalties(cls, value):
        numbers = re.findall(r"\d+", value or "")
        return (
            int(numbers[0]) if numbers else 0,
            int(numbers[1]) if len(numbers) > 1 else 0,
        )

    @classmethod
    def _match_players(cls, db, rows):
        external_ids = [str(row["external_player_id"]) for row in rows]
        known_identities = db.execute(text("""
            SELECT pei.external_id, pei.player_id, t.name
            FROM player_external_identities pei
            JOIN players p ON p.id = pei.player_id
            JOIN teams t ON t.id = p.team_id
            WHERE pei.source = 'fantacalcio'
              AND pei.external_id = ANY(:external_ids)
        """), {"external_ids": external_ids}).all()
        rows_by_external_id = {
            int(row["external_player_id"]): row for row in rows
        }
        matches = {}
        for external_id, player_id, team_name in known_identities:
            source_row = rows_by_external_id.get(int(external_id))
            if source_row and cls._team_matches(source_row, team_name):
                matches[int(external_id)] = player_id
        players = (
            db.query(Player, Team)
            .join(Team, Team.id == Player.team_id)
            .filter(Player.status == "ACTIVE")
            .all()
        )
        for row in rows:
            if row["external_player_id"] in matches:
                continue
            external_tokens = cls._tokens(row["player_name"])
            external_compact = cls._normal(row["player_name"]).replace(" ", "")
            candidates = []
            for player, team in players:
                player_tokens = cls._tokens(player.name)
                player_compact = cls._normal(player.name).replace(" ", "")
                if not external_tokens:
                    continue
                team_match = cls._team_matches(row, team.name)
                shared_tokens = external_tokens & player_tokens
                name_match = (
                    external_tokens == player_tokens
                    or external_tokens.issubset(player_tokens)
                    or player_tokens.issubset(external_tokens)
                    or (
                        team_match
                        and any(len(token) >= 4 for token in shared_tokens)
                    )
                    or (
                        team_match
                        and len(external_compact) >= 5
                        and external_compact in player_compact
                    )
                )
                if not name_match:
                    continue
                candidates.append((player, team_match))
            preferred = [player for player, team_match in candidates if team_match]
            if len(preferred) == 1:
                matches[row["external_player_id"]] = preferred[0].id
        for external_id, player_id in matches.items():
            db.execute(text("""
                INSERT INTO player_external_identities
                    (player_id, source, external_id)
                VALUES (:player_id, 'fantacalcio', :external_id)
                ON CONFLICT DO NOTHING
            """), {
                "player_id": player_id,
                "external_id": str(external_id),
            })
        return matches

    @classmethod
    def _tokens(cls, value):
        return {
            token for token in cls._normal(value).split()
            if len(token) > 1
        }

    @classmethod
    def _team_matches(cls, row, team_name):
        team_slug = cls._normal(row.get("team_slug") or "")
        normalized_team = cls._normal(team_name)
        return bool(
            team_slug
            and (
                team_slug in normalized_team
                or normalized_team in team_slug
                or (
                    team_slug == "inter"
                    and normalized_team == "internazionale"
                )
                or (team_slug == "verona" and "verona" in normalized_team)
            )
        )

    @staticmethod
    def _normal(value):
        plain = unicodedata.normalize("NFKD", (value or "").casefold())
        return " ".join(
            re.sub(
                r"[^a-z0-9]+",
                " ",
                "".join(
                    char for char in plain
                    if not unicodedata.combining(char)
                ),
            ).split()
        )

    @staticmethod
    def _quotation_insert_sql():
        return """
            INSERT INTO fantacalcio_quotation_snapshots (
                run_id, player_id, external_player_id, player_name,
                team_code, team_slug, classic_role, mantra_roles,
                classic_initial, classic_current, classic_fvm,
                mantra_initial, mantra_current, mantra_fvm
            ) VALUES (
                :run_id, :player_id, :external_player_id, :player_name,
                :team_code, :team_slug, :classic_role,
                CAST(:mantra_roles AS JSONB),
                :classic_initial, :classic_current, :classic_fvm,
                :mantra_initial, :mantra_current, :mantra_fvm
            )
        """

    @staticmethod
    def _stat_insert_sql():
        return """
            INSERT INTO fantacalcio_stat_snapshots (
                run_id, player_id, external_player_id, player_name,
                team_code, team_slug, classic_role, mantra_roles,
                appearances, average_rating, fantasy_average, goals,
                goals_conceded, penalties_scored, penalties_taken,
                penalties_saved, assists, yellow_cards, red_cards
            ) VALUES (
                :run_id, :player_id, :external_player_id, :player_name,
                :team_code, :team_slug, :classic_role,
                CAST(:mantra_roles AS JSONB),
                :appearances, :average_rating, :fantasy_average, :goals,
                :goals_conceded, :penalties_scored, :penalties_taken,
                :penalties_saved, :assists, :yellow_cards, :red_cards
            )
        """

    @staticmethod
    def _table_name(data_type):
        if data_type == "quotations":
            return "fantacalcio_quotation_snapshots"
        if data_type == "statistics":
            return "fantacalcio_stat_snapshots"
        raise ValueError("Tipo dati Fantacalcio.it non valido.")

    @staticmethod
    def _serialize(row):
        return {
            key: (
                value.isoformat()
                if isinstance(value, datetime)
                else value
            )
            for key, value in row.items()
        }

    @staticmethod
    def _clamp(value):
        return max(0.0, min(1.0, float(value)))

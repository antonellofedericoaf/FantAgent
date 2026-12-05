from app.normalization.player_names import TRANSLITERATION
import json
import re
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup
from sqlalchemy import text

from app.database.connection import SessionLocal
from app.database.models import Player, Team
from app.normalization.team_names import same_team, canonical_team_name
from app.services.quotation_forecast_service import QuotationForecastService


class FantacalcioService:

    QUOTATIONS_URL = "https://www.fantacalcio.it/quotazioni-fantacalcio"
    STATS_URL = "https://www.fantacalcio.it/statistiche-serie-a"
    MODEL_VERSION = "fantacalcio_value_v1.1"
    APPEARANCE_SOURCE_PRIORITY = {"api_football": 0, "diretta": 1, "manual": 2}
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

    def latest(self, data_type, season=None, as_of=None):
        table_name = self._table_name(data_type)
        db = SessionLocal()
        try:
            run = db.execute(text("""
                SELECT id, data_type, season, source_url, captured_at,
                       row_count, matched_count
                FROM fantacalcio_import_runs
                WHERE data_type = :data_type
                  AND (:season IS NULL OR season = :season)
                  AND (:as_of IS NULL OR captured_at <= :as_of)
                ORDER BY captured_at DESC, id DESC
                LIMIT 1
            """), {
                "data_type": data_type,
                "season": season,
                "as_of": as_of,
            }).mappings().first()
            if not run:
                return {"run": None, "rows": []}
            rows = db.execute(text(f"""
                SELECT *
                FROM {table_name}
                WHERE run_id = :run_id
                ORDER BY player_name
            """), {"run_id": run["id"]}).mappings().all()
            from app.services.vt90_service import Vt90Service
            vt90=Vt90Service(db.get_bind());lookup=vt90.load(season) if season else {}
            output=[]
            for row in rows:
                item=self._serialize(dict(row))
                item.update(vt90.season_averages(lookup,item.get('player_id'),135))
                output.append(item)
            return {"run": self._serialize(dict(run)), "rows": output}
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
        quotation_result = self.latest("quotations", season)
        quotes = quotation_result["rows"]
        as_of = (quotation_result["run"] or {}).get("captured_at")
        statistics_result = self.latest("statistics", season, as_of=as_of)
        stats = statistics_result["rows"]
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
                .filter(Player.id.in_(player_ids), Player.status == "ACTIVE")
                .all()
            )
            identity_rows = db.execute(text("""
                SELECT external_id, player_id
                FROM player_external_identities
                WHERE source = 'fantacalcio'
                  AND external_id = ANY(:external_ids)
            """), {
                "external_ids": [str(q["external_player_id"]) for q in quotes],
            }).all()
            identities = {str(row[0]): row[1] for row in identity_rows}
        finally:
            db.close()
        internal = self._internal_metrics(
            list(current_teams),
            season,
            as_of=as_of,
        )
        runs, snapshots = self._quotation_dataset(season)
        transitions = QuotationForecastService.transitions(runs, snapshots)
        transitions_by_player = defaultdict(list)
        for transition in transitions:
            transitions_by_player[transition["external_player_id"]].append(transition)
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
                or identities.get(str(quote["external_player_id"]), player_id) != player_id
            ):
                continue
            fc_stat = stats_by_external.get(
                quote["external_player_id"], {}
            )
            if fc_stat and (
                fc_stat.get("player_id") != player_id
                or not self._team_matches(fc_stat, current_team)
            ):
                fc_stat = {}
            metrics = internal.get(player_id, {})
            assessment = self._assessment(quote, fc_stat, metrics)
            ranked.append({
                **quote,
                "fantacalcio_stats": fc_stat,
                "system_metrics": metrics,
                **assessment,
                "quotation_history_metadata": QuotationForecastService.coverage(
                    transitions_by_player[quote["external_player_id"]]
                ),
                "identity_evidence": (
                    "external_identity_and_current_senior_team"
                    if str(quote["external_player_id"]) in identities
                    else "snapshot_identity_and_current_senior_team"
                ),
                "evidence_as_of": as_of,
                "statistics_run": statistics_result["run"],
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
                "Punteggio e percentuali euristici non calibrati; "
                "non sono probabilità validate di variazione della QA."
            ),
            "quotation_history_metadata": QuotationForecastService.coverage(transitions),
            "forecast_kind": "heuristic",
            "calibrated": False,
            "rows": ranked[:limit],
        }

    def forecast(self, season, external_player_id, canonical=None):
        rows = (canonical if canonical is not None else self.deals(season, limit=10_000))["rows"]
        selected = next(
            (
                row for row in rows
                if row["external_player_id"] == external_player_id
            ),
            None,
        )
        if selected is None:
            raise ValueError("Calciatore non trovato nelle ultime quotazioni.")
        runs, snapshots = self._quotation_dataset(season, external_player_id)
        from copy import deepcopy
        selected=deepcopy(selected)
        selected["model_version"]=self.MODEL_VERSION
        selected["quotation_history"] = [self._serialize(row) for row in snapshots]
        transitions = QuotationForecastService.transitions(runs, snapshots)
        selected["quotation_transitions"] = [
            self._serialize(row) for row in transitions
        ]
        selected["quotation_backtest"] = QuotationForecastService.backtest(transitions)
        from app.services.fantacalcio_insights_service import explain_value
        selected["value_explanation"]=explain_value(selected)
        return selected

    def _assessment(self, quote, fc_stat, metrics):
        qa = float(quote.get("classic_current") or 1)
        starts = self._clamp(metrics.get("recent_starter_rate") or 0)
        system_rating = metrics.get("average_rating")
        fc_rating = fc_stat.get("average_rating")
        fantasy_average = fc_stat.get("fantasy_average")
        appearances = max(
            metrics.get("appearances", 0),
            fc_stat.get("appearances", 0) or 0,
        )
        rating = fc_rating if fc_rating is not None else system_rating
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
        played_last = (
            metrics.get("played_last_match")
            if metrics.get("last_match_observed", True) else None
        )
        trend_signal = (
            gap * 0.48
            + (starts - 0.5) * 0.22
            + (fantasy_score - 0.35) * 0.20
            + (rating_score - 0.35) * 0.10
        )
        # Keep the existing value signal explicitly heuristic. Stability has
        # its own mass; no utility score is presented as a calibrated QA model.
        up = self._clamp(0.5 + trend_signal)
        down = self._clamp(0.5 - trend_signal)
        stable = 1 - max(up, down)
        total = up + down + stable
        increase_probability = round(up / total * 100, 1)
        decrease_probability = round(down / total * 100, 1)
        if played_last is False:
            increase_probability = min(increase_probability, 35.0)
        stable_probability = round(100 - increase_probability - decrease_probability, 1)

        if increase_probability >= 62:
            forecast = "probabile_aumento"
        elif decrease_probability >= 62:
            forecast = "rischio_diminuzione"
        else:
            forecast = "stabile"

        reasons = []
        starter_observed = metrics.get(
            "starter_rate_observed", metrics.get("recent_starter_rate") is not None
        )
        reasons.append(
            f"Titolarità recente {round(starts * 100)}%"
            if starter_observed else "Titolarità recente non disponibile"
        )
        if fantasy_average is not None:
            reasons.append(f"Fantamedia {fantasy_average:.2f}")
        if rating is not None:
            reasons.append(f"Voto medio {rating:.2f}")
        reasons.append(f"QA attuale {int(qa)}")
        if played_last is False:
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
            self._clamp(appearances / 10)
            * float(metrics.get("recent_evidence_coverage") or 0) * 100, 1
        )
        return {
            "deal_score": deal_score,
            "performance_score": round(performance * 100, 1),
            "value_score_kind": "heuristic_fantasy_utility",
            "forecast_kind": "heuristic",
            "calibrated": False,
            "calibration_status": "no_validated_calibration",
            "expected_qa_change": None,
            "forecast_horizon": "next_distinct_observed_update",
            "probability_interpretation": "uncalibrated_heuristic_weights",
            "confidence_kind": "evidence_coverage",
            "rating_source": (
                "fantacalcio" if fc_rating is not None
                else metrics.get("rating_source")
            ),
            "forecast": forecast,
            "increase_probability": increase_probability,
            "decrease_probability": decrease_probability,
            "stable_probability": stable_probability,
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

    def _internal_metrics(self, player_ids, season, as_of=None):
        if not player_ids:
            return {}
        db = SessionLocal()
        try:
            player_teams = dict(
                db.query(Player.id, Team.name)
                .join(Team, Team.id == Player.team_id)
                .filter(Player.id.in_(set(player_ids)), Player.status == "ACTIVE")
                .all()
            )
            rows = db.execute(text("""
                SELECT a.id, a.player_id, a.match_id, a.source,
                       a.played, a.starter, a.minutes, a.goals, a.assists,
                       COALESCE(adv.rating, a.rating) AS rating,
                       CASE WHEN adv.rating IS NOT NULL THEN 'api_football'
                            ELSE a.source END AS rating_source
                FROM appearances a
                JOIN matches m ON m.id = a.match_id
                LEFT JOIN appearance_advanced_stats adv
                  ON adv.appearance_id = a.id AND adv.source = 'api_football'
                WHERE a.player_id = ANY(:player_ids)
                  AND a.source = ANY(:sources)
                  AND m.football_season = :season
                  AND m.competition_scope = 'club'
                  AND m.is_friendly IS FALSE
                  AND m.status IN ('completed', 'finished')
            """), {
                "player_ids": list(player_teams),
                "sources": list(self.APPEARANCE_SOURCE_PRIORITY),
                "season": season,
            }).mappings().all()
            # Include only fixtures with trusted basic evidence. Legacy-only
            # fixtures must not become denominator matches or implied absences.
            matches = db.execute(text("""
                SELECT m.*
                FROM matches m
                WHERE m.football_season = :season
                  AND m.competition_scope = 'club'
                  AND m.is_friendly IS FALSE
                  AND m.status IN ('completed', 'finished')
                  AND EXISTS (
                    SELECT 1 FROM appearances a
                    WHERE a.match_id = m.id AND a.source = ANY(:sources)
                  )
            """), {
                "season": season, "sources": list(self.APPEARANCE_SOURCE_PRIORITY),
            }).mappings().all()
            output=self._evidence_metrics(rows, matches, player_teams, season, as_of=as_of)
            if season:
                from app.services.vt90_service import Vt90Service
                store=Vt90Service(db.get_bind())
                lookup=store.load(season)
                if as_of is not None:
                    cutoff=QuotationForecastService.timestamp(as_of) or datetime.now(timezone.utc)
                    eligible_ids={m['id'] for m in matches if self._fixture_time(m) is not None
                                  and self._fixture_time(m)<=cutoff
                                  and (m.get('kickoff_at') or self._fixture_time(m).date()<cutoff.date())}
                    lookup={key:value for key,value in lookup.items() if value.get('match_id') in eligible_ids}
                index=store.summary_index(lookup)
                for pid,metrics in output.items():
                    metrics.update(index.get(pid,{}))
                    metrics['vt90_as_of']=str(as_of) if as_of else None
                    metrics['vt90_model_version']=store.MODEL_VERSION
            return output
        finally:
            db.close()

    @classmethod
    def _senior_name(cls, value):
        normalized = cls._normal(value)
        return bool(normalized) and not re.search(
            r"\b(?:u\s*\d{2}|under\s*\d{2}|primavera|youth|junior\w*|"
            r"reserve\w*|femminile|women|b|ii|next gen)\b", normalized
        )

    @classmethod
    def _fixture_time(cls, match):
        parsed = QuotationForecastService.timestamp(match.get("kickoff_at"))
        if parsed:
            return parsed
        for pattern in ("%d.%m.%y", "%Y-%m-%d"):
            try:
                return datetime.strptime(match.get("date") or "", pattern).replace(
                    tzinfo=timezone.utc
                )
            except (ValueError, TypeError):
                pass
        return None

    @classmethod
    def _evidence_metrics(cls, rows, matches, player_teams, season, as_of=None):
        from functools import cache
        same_club = cache(same_team)
        senior_name = cache(cls._senior_name)
        cutoff = QuotationForecastService.timestamp(as_of) or datetime.now(timezone.utc)
        eligible = {}
        fixture_keys = {}
        for match in matches:
            kickoff = cls._fixture_time(match)
            if (
                match.get("football_season") != season
                or match.get("competition_scope") != "club"
                or match.get("is_friendly") is not False
                or match.get("status") not in {"completed", "finished"}
                or not senior_name(match.get("home_team"))
                or not senior_name(match.get("away_team"))
                or not senior_name(match.get("competition"))
                or cls._normal(match.get("competition_type")) in {"youth", "national", "friendly"}
                or kickoff is None or kickoff > cutoff
                or (not match.get("kickoff_at") and kickoff.date() >= cutoff.date())
            ):
                continue
            # Collapse provider copies of the same senior fixture before
            # choosing evidence; IDs and row insertion order are not precedence.
            key = (
                kickoff.date().isoformat(),
                tuple(sorted((canonical_team_name(match["home_team"]),
                              canonical_team_name(match["away_team"])))),
            )
            eligible[match["id"]] = dict(match, _time=kickoff, _key=key)
            fixture_keys.setdefault(key, eligible[match["id"]])

        grouped = defaultdict(dict)
        for row in rows:
            player_id = row["player_id"]
            team = player_teams.get(player_id)
            match = eligible.get(row["match_id"])
            if (
                not team or not senior_name(team) or not match
                or row.get("source") not in cls.APPEARANCE_SOURCE_PRIORITY
                or not (same_club(team, match["home_team"]) or same_club(team, match["away_team"]))
            ):
                continue
            key = match["_key"]
            existing = grouped[player_id].get(key)
            priority = (cls.APPEARANCE_SOURCE_PRIORITY[row["source"]], -row.get("id", 0))
            if existing is None or priority < existing[0]:
                grouped[player_id][key] = (priority, dict(row))

        result = {}
        for player_id, team in player_teams.items():
            if not senior_name(team):
                continue
            team_matches = sorted((
                match for match in fixture_keys.values()
                if same_club(team, match["home_team"]) or same_club(team, match["away_team"])
            ), key=lambda m: m["_time"], reverse=True)
            by_match = {key: value[1] for key, value in grouped[player_id].items()}
            played = [row for row in by_match.values() if row.get("played")]
            recent = [by_match.get(match["_key"]) for match in team_matches[:5]]
            known = [row for row in recent if row is not None]
            ratings = [r["rating"] for r in played if r.get("rating") is not None]
            result[player_id] = {
                "appearances": len(played),
                # Missing records are unknown. Keep the actual fixture
                # denominator and expose coverage rather than inventing starts.
                "recent_starter_rate": (
                    sum(bool(r.get("starter")) for r in known) / len(recent)
                    if recent and known else 0.0
                ),
                "starter_rate_observed": bool(known),
                "played_last_match": (
                    bool(recent[0].get("played"))
                    if recent and recent[0] is not None else False
                ),
                "last_match_observed": bool(
                    recent and recent[0] is not None and recent[0].get("played") is not None
                ),
                "recent_team_matches": len(recent),
                "starter_rate_kind": "observed_starts_per_team_fixture",
                "recent_observed_matches": len(known),
                "recent_evidence_coverage": len(known) / len(recent) if recent else 0,
                "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
                "rating_source": "+".join(sorted({
                    r.get("rating_source") or r["source"] for r in played
                    if r.get("rating") is not None
                })) or None,
                "minutes": sum(r.get("minutes") or 0 for r in played),
                "goals": sum(r.get("goals") or 0 for r in played),
                "assists": sum(r.get("assists") or 0 for r in played),
                "sources": sorted({r["source"] for r in by_match.values()}),
                "source_precedence": list(cls.APPEARANCE_SOURCE_PRIORITY),
                "advanced_source": "api_football",
                "scope": "current_senior_club_official",
                "cutoff_kind": "fixture_time_not_observation_availability",
                "as_of": cutoff.isoformat(),
            }
        return result

    def _quotation_dataset(self, season, external_player_id=None):
        db = SessionLocal()
        try:
            runs = db.execute(text("""
                SELECT r.*, to_jsonb(r) AS import_metadata
                FROM fantacalcio_import_runs r
                WHERE r.data_type = 'quotations' AND r.season = :season
                ORDER BY r.captured_at, r.id
            """), {"season": season}).mappings().all()
            snapshots = db.execute(text("""
                SELECT q.*, r.season, r.captured_at AS import_captured_at,
                       to_jsonb(r) AS import_metadata
                FROM fantacalcio_quotation_snapshots q
                JOIN fantacalcio_import_runs r ON r.id = q.run_id
                WHERE r.data_type = 'quotations' AND r.season = :season
                  AND (:external_player_id IS NULL
                       OR q.external_player_id = :external_player_id)
                ORDER BY r.captured_at, r.id, q.id
            """), {
                "season": season, "external_player_id": external_player_id,
            }).mappings().all()
            return [dict(r) for r in runs], [dict(r) for r in snapshots]
        finally:
            db.close()

    def _quotation_history(self, external_player_id, season):
        _, snapshots = self._quotation_dataset(season, external_player_id)
        return [self._serialize(row) for row in snapshots]

    def quotation_backtest(self, season):
        runs, snapshots = self._quotation_dataset(season)
        return QuotationForecastService.backtest(
            QuotationForecastService.transitions(runs, snapshots)
        )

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
            SELECT pei.external_id, pei.player_id, t.name, p.name
            FROM player_external_identities pei
            JOIN players p ON p.id = pei.player_id
            JOIN teams t ON t.id = p.team_id
            WHERE pei.source = 'fantacalcio'
              AND p.status = 'ACTIVE'
              AND pei.external_id = ANY(:external_ids)
        """), {"external_ids": external_ids}).all()
        rows_by_external_id = {
            int(row["external_player_id"]): row for row in rows
        }
        matches = {}
        for external_id, player_id, team_name, player_name in known_identities:
            source_row = rows_by_external_id.get(int(external_id))
            if source_row and cls._team_matches(source_row, team_name) and cls._initials_match(source_row["player_name"], player_name):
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
                if not external_tokens or not cls._initials_match(row["player_name"], player.name):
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
    def _initials_match(cls, quoted, full_name):
        tokens = cls._normal(quoted).split()
        initials = [token for token in tokens if len(token) == 1]
        surname = {token for token in tokens if len(token) > 1}
        given = [token for token in cls._normal(full_name).split() if token not in surname]
        return not initials or all(any(token.startswith(initial) for token in given) for initial in initials)

    @classmethod
    def _tokens(cls, value):
        return {
            token for token in cls._normal(value).split()
            if len(token) > 1
        }

    @classmethod
    def _team_matches(cls, row, team_name):
        team_slug = row.get("team_slug") or ""
        return (
            cls._senior_name(team_slug)
            and cls._senior_name(team_name)
            and same_team(team_slug, team_name)
        )

    @staticmethod
    def _normal(value):
        plain = unicodedata.normalize("NFKD", (value or "").translate(TRANSLITERATION).casefold())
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

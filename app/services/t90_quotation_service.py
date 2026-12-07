"""Experimental T90 Leagues prices; legacy quotations and prediction engines are untouched."""
from collections import defaultdict
import hashlib
import json
import math
from fastapi import HTTPException
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.t90_competition_data_service import T90CompetitionDataService, ROLES, full_name

MODEL = "t90-price-preview-0.1"
CAPS = {"P": 25, "D": 30, "C": 40, "A": 60}
PRIOR_MINUTES = 270


def draft_price(role, season_fv, recent_fv, season_share, recent_share):
    """A transparent, uncalibrated starting candidate. Outputs are always drafts."""
    if role not in CAPS:
        return None
    quality = lambda fv: max(0., min(1., (fv-5.)/3.))
    strength = .7*quality(season_fv)+.3*quality(recent_fv)
    involvement = max(0., min(1., .6*season_share+.4*recent_share))
    return max(1, min(CAPS[role], round(1+(CAPS[role]-1)*(strength*math.sqrt(involvement))**1.5)))


class T90QuotationService:
    def __init__(self, competition, season, engine=None):
        self.engine = engine or default_engine
        self.data = T90CompetitionDataService(competition, season, self.engine)
        self.scope = self.data.scope

    def recompute(self):
        from app.services.t90_competition_import_service import LOCK_KEY
        with self.engine.connect() as lock:
            acquired=lock.execute(text("SELECT pg_try_advisory_lock(:key)"),{"key":LOCK_KEY}).scalar()
            lock.commit()
            if not acquired:
                raise HTTPException(409,"Import o calcolo già in corso; riprova al termine.")
            try:
                return self._recompute()
            finally:
                lock.execute(text("SELECT pg_advisory_unlock(:key)"),{"key":LOCK_KEY})
                lock.commit()

    def _recompute(self):
        data = self.data.data()
        votes = self.data.ratings(data)
        profiles = {r["external_player_id"]: r["payload"] for r in data["player_profile"]}
        by_player = defaultdict(list)
        fixtures = {r["external_fixture_id"]: r["payload"] for r in data["fixture_detail"]}
        team_games = defaultdict(list)
        for fid, fixture in fixtures.items():
            for side in ("home", "away"):
                team_games[fixture["teams"][side]["id"]].append((fixture["fixture"]["date"], fid))
        for row in votes:
            by_player[row["player_id"]].append(row)
        output = []
        for row in data["squad_player"]:
            pid, tid = row["external_player_id"], row["external_team_id"]
            role = ROLES.get(row["payload"].get("position"))
            if role not in CAPS:
                continue
            games = sorted(team_games[tid])
            recent_ids = {fid for _, fid in games[-3:]}
            player_votes = by_player[pid]
            usable = [v for v in player_votes if v["fantasy_vote"] is not None and (v["minutes"] or 0)>0]
            current_team_votes = [v for v in player_votes if v["team_id"] == tid]
            minutes = sum(v["minutes"] or 0 for v in current_team_votes)
            recent_minutes = sum(v["minutes"] or 0 for v in current_team_votes if v["fixture_id"] in recent_ids)
            def shrunk(items):
                mins = sum(v["minutes"] or 0 for v in items)
                return (6.*PRIOR_MINUTES+sum(float(v["fantasy_vote"])*(v["minutes"] or 0) for v in items))/(PRIOR_MINUTES+mins)
            season_fv, recent_fv = shrunk(usable), shrunk([v for v in usable if v["fixture_id"] in recent_ids])
            share = minutes/(90*len(games)) if games else 0
            recent_share = recent_minutes/(90*len(recent_ids)) if recent_ids else 0
            quote = draft_price(role, season_fv, recent_fv, share, recent_share)
            features = {"name": full_name(profiles.get(pid, row["payload"])), "role": role, "team_id": tid,
                        "season_fv": season_fv, "recent_fv": recent_fv, "season_share": share,
                        "recent_share": recent_share, "minutes": minutes, "samples": len(usable),
                        "unusable_samples": sum(v["vt90"] is not None and v["fantasy_vote"] is None for v in player_votes),
                        "role_cap": CAPS[role], "prior_minutes": PRIOR_MINUTES,
                        "season_weight": .7, "recent_weight": .3, "official": False,
                        "fixture_inputs": sorted((v["fixture_id"], v["source_hash"]) for v in player_votes)}
            digest = hashlib.sha256(json.dumps([MODEL, features], sort_keys=True).encode()).hexdigest()
            output.append({**self.scope, "player": pid, "model": MODEL, "hash": digest,
                           "price": quote, "features": json.dumps(features, allow_nan=False)})
        with self.engine.begin() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                      {"key": "t90-quotes:"+str(self.data.league)+":"+self.data.season})
            if output:
                c.execute(text("""INSERT INTO t90_competition_quotations
                    (league_id,season,player_id,model_version,source_hash,generated_price,features)
                    VALUES(:league,:season,:player,:model,:hash,:price,CAST(:features AS jsonb))
                    ON CONFLICT(league_id,season,player_id) DO UPDATE SET
                     model_version=EXCLUDED.model_version,source_hash=EXCLUDED.source_hash,
                     generated_price=EXCLUDED.generated_price,features=EXCLUDED.features,
                     revision=t90_competition_quotations.revision+1,calculated_at=now(),updated_at=now()
                    WHERE t90_competition_quotations.source_hash<>EXCLUDED.source_hash"""), output)
        return {"draft": True, "model": MODEL, "players": len(output), "active_in_game": False}

    def listing(self, query="", role=None, team=None):
        self.data.data()  # Ensure season exists and scope is supported.
        with self.engine.connect() as c:
            rows = [dict(r) for r in c.execute(text("""SELECT player_id,generated_price,manual_price,
                COALESCE(manual_price,generated_price) AS price,manual_reason,features,revision,
                calculated_at,updated_at,model_version FROM t90_competition_quotations
                WHERE league_id=:league AND season=:season ORDER BY COALESCE(manual_price,generated_price) DESC,player_id"""),
                self.scope).mappings()]
        from app.services.t90_competition_data_service import search_key
        items = []
        for row in rows:
            features = row.pop("features")
            row.update(name=features["name"], role=features["role"], team_id=features["team_id"],
                       minutes=features["minutes"], samples=features["samples"],
                       season_fv=round(features["season_fv"], 2), recent_fv=round(features["recent_fv"], 2),
                       season_share=round(features["season_share"], 3), recent_share=round(features["recent_share"], 3),
                       manual=row["manual_price"] is not None)
            if role and row["role"] != role or team and row["team_id"] != team or query and search_key(query) not in search_key(row["name"]):
                continue
            items.append(row)
        return {"items": items, "draft": True, "model": MODEL, "active_in_game": False,
                "parameters": {"role_caps": CAPS, "prior_minutes": PRIOR_MINUTES, "season_weight": .7, "recent_weight": .3},
                "calibrated": False}

    def change(self, player_id, price, revision, reason, user):
        if not user or user.get("role") != "admin" or not user.get("is_superuser") or user.get("status", "active") != "active":
            raise HTTPException(403, "Solo l’amministratore del sito può modificare le quotazioni.")
        with self.engine.begin() as c:
            row = c.execute(text("""SELECT * FROM t90_competition_quotations
                WHERE league_id=:league AND season=:season AND player_id=:player FOR UPDATE"""),
                {**self.scope, "player": player_id}).mappings().first()
            if row is None:
                raise HTTPException(404, "Quotazione non trovata.")
            if row["revision"] != revision:
                raise HTTPException(409, "La quotazione è cambiata. Aggiorna i dati prima di salvarla.")
            if price is not None and (type(price) is not int or not 1 <= price <= 200):
                raise HTTPException(422, "Prezzo non valido.")
            if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 500:
                raise HTTPException(422, "Inserisci una motivazione da 5 a 500 caratteri.")
            before = row["manual_price"] if row["manual_price"] is not None else row["generated_price"]
            after = price if price is not None else row["generated_price"]
            c.execute(text("""UPDATE t90_competition_quotations SET manual_price=:price,manual_reason=:reason,
                manual_actor_id=:actor,revision=revision+1,updated_at=now()
                WHERE league_id=:league AND season=:season AND player_id=:player"""),
                {**self.scope, "player": player_id, "price": price, "reason": reason.strip(), "actor": user["id"]})
            c.execute(text("""INSERT INTO t90_competition_quotation_changes
                (league_id,season,player_id,actor_id,previous_price,new_price,previous_manual_price,
                 new_manual_price,reason,revision)
                VALUES(:league,:season,:player,:actor,:before,:after,:previous,:price,:reason,:revision)"""),
                {**self.scope, "player": player_id, "actor": user["id"], "before": before, "after": after,
                 "previous": row["manual_price"], "price": price, "reason": reason.strip(), "revision": revision+1})
        return {"saved": True, "price": after, "revision": revision+1, "draft": True}

    def history(self, player_id):
        with self.engine.connect() as c:
            return {"items": [dict(r) for r in c.execute(text("""SELECT previous_price,new_price,
                previous_manual_price,new_manual_price,reason,revision,actor_id,created_at
                FROM t90_competition_quotation_changes WHERE league_id=:league AND season=:season
                AND player_id=:player ORDER BY id DESC LIMIT 100"""),
                {**self.scope, "player": player_id}).mappings()]}

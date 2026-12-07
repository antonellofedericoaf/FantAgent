"""Provider data staging; no writes to teams, players, matches or Serie A datasets."""
import json
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.services.api_football_dataset_store import ApiFootballDatasetStore


class T90CompetitionStore:
    request_key = staticmethod(ApiFootballDatasetStore.request_key)

    def __init__(self, league_id, season, engine=None):
        if league_id not in (39, 140):
            raise ValueError("Archivio estero non configurato per questo campionato.")
        self.league_id, self.season = league_id, season
        self.engine = engine or default_engine

    @property
    def scope(self):
        return {"league": self.league_id, "season": self.season}

    def cached(self, key):
        with self.engine.connect() as c:
            row = c.execute(text("""SELECT * FROM t90_competition_responses
                WHERE league_id=:league AND season=:season AND request_key=:key
                AND status IN ('complete','empty')"""), {**self.scope, "key": key}).mappings().first()
        return dict(row) if row else None

    def save_response(self, key, endpoint, parameters, response):
        if endpoint == "status" or any("key" in k.lower() or "token" in k.lower() for k in parameters):
            raise ValueError("Credenziali e dati account non possono essere archiviati.")
        with self.engine.begin() as c:
            c.execute(text("""INSERT INTO t90_competition_responses
                (league_id,season,request_key,endpoint,parameters,response,status)
                VALUES(:league,:season,:key,:endpoint,CAST(:params AS jsonb),CAST(:data AS jsonb),:status)
                ON CONFLICT(league_id,season,request_key) DO UPDATE SET
                 response=EXCLUDED.response,status=EXCLUDED.status,fetched_at=now()"""),
                {**self.scope, "key": key, "endpoint": endpoint, "params": json.dumps(parameters),
                 "data": json.dumps(response), "status": "complete" if response else "empty"})

    def incomplete(self, key):
        with self.engine.begin() as c:
            c.execute(text("""UPDATE t90_competition_responses SET status='partial'
                WHERE league_id=:league AND season=:season AND request_key=:key"""),
                {**self.scope, "key": key})

    def record(self, kind, identity, payload, *, team=None, player=None, fixture=None, temporal="season"):
        return {**self.scope, "kind": kind, "identity": str(identity), "team": team, "player": player,
                "fixture": fixture, "temporal": temporal, "payload": json.dumps(payload, ensure_ascii=False)}

    def replace(self, key, records):
        """Replace one complete response atomically, removing disappeared snapshot rows."""
        with self.engine.begin() as c:
            c.execute(text("""DELETE FROM t90_competition_datasets
                WHERE league_id=:league AND season=:season AND request_key=:key"""), {**self.scope, "key": key})
            if records:
                c.execute(text("""INSERT INTO t90_competition_datasets
                    (league_id,season,kind,external_id,external_team_id,external_player_id,
                     external_fixture_id,temporal_scope,payload,request_key)
                    VALUES(:league,:season,:kind,:identity,:team,:player,:fixture,:temporal,CAST(:payload AS jsonb),:key)
                    ON CONFLICT(league_id,season,kind,external_id) DO UPDATE SET
                     payload=EXCLUDED.payload,request_key=EXCLUDED.request_key,imported_at=now(),
                     external_team_id=EXCLUDED.external_team_id,external_player_id=EXCLUDED.external_player_id,
                     external_fixture_id=EXCLUDED.external_fixture_id,temporal_scope=EXCLUDED.temporal_scope"""),
                    [{**r, "key": key} for r in records])
        return len(records)

    def inventory(self):
        with self.engine.connect() as c:
            return [dict(row) for row in c.execute(text("""SELECT kind,count(*) AS records,
                min(imported_at) AS first_import,max(imported_at) AS last_import
                FROM t90_competition_datasets WHERE league_id=:league AND season=:season
                GROUP BY kind ORDER BY kind"""), self.scope).mappings()]

    def update_run(self, run_id, status, requests, cache_hits, summary):
        with self.engine.begin() as c:
            c.execute(text("""INSERT INTO t90_competition_import_runs
                (id,league_id,season,status,requests_made,cache_hits,summary,finished_at)
                VALUES(:id,:league,:season,:status,:requests,:hits,CAST(:summary AS jsonb),
                  CASE WHEN :status='running' THEN NULL ELSE now() END)
                ON CONFLICT(id) DO UPDATE SET status=EXCLUDED.status,requests_made=EXCLUDED.requests_made,
                 cache_hits=EXCLUDED.cache_hits,summary=EXCLUDED.summary,updated_at=now(),
                 finished_at=EXCLUDED.finished_at"""),
                {**self.scope, "id": run_id, "status": status, "requests": requests,
                 "hits": cache_hits, "summary": json.dumps(summary, default=str)})

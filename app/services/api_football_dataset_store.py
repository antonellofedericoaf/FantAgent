"""Idempotent storage of public API-Football data, never auth/account payloads."""
import hashlib
import json
from datetime import datetime, timezone
from sqlalchemy import text
from app.database.connection import engine as default_engine
from app.normalization.team_names import canonical_team_name


class ApiFootballDatasetStore:
    def __init__(self, engine=None):
        self.engine = engine or default_engine
        self.teams = {}
        self.players = {}
        self.matches = {}
        self.reload_links()

    def reload_links(self):
        with self.engine.connect() as connection:
            self.players = {str(row.external_id): row.player_id for row in connection.execute(text(
                "SELECT external_id,player_id FROM player_external_identities WHERE source='api_football'"))}
            self.matches = {str(row.external_id): row.match_id for row in connection.execute(text(
                "SELECT external_id,match_id FROM match_external_identities WHERE source='api_football'"))}
            self.teams = {canonical_team_name(row.name): row.id for row in connection.execute(text("SELECT id,name FROM teams"))}

    @staticmethod
    def request_key(endpoint, parameters):
        return hashlib.sha256(json.dumps([endpoint, parameters],sort_keys=True,separators=(",", ":")).encode()).hexdigest()

    def cached(self, key, today):
        with self.engine.connect() as connection:
            row = connection.execute(text("SELECT * FROM api_football_responses WHERE request_key=:key"), {"key":key}).mappings().first()
        if row:
            fetched_on=row["fetched_at"].date()
            if row["status"]=="error" and fetched_on!=datetime.now(timezone.utc).date():
                return None
            if today is None or fetched_on==today:
                return dict(row)
        return None

    def save_response(self, key, endpoint, parameters, response, error=None):
        # Only the validated response field is retained, never provider envelopes.
        if endpoint == "status" or any("key" in k.lower() or "token" in k.lower() for k in parameters):
            raise ValueError("Credentials/account data cannot enter the football archive.")
        count = len(response) if isinstance(response,list) else int(bool(response))
        status = "error" if error else "complete" if count else "empty"
        with self.engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO api_football_responses(request_key,endpoint,parameters,response,status,error_message,record_count)
                VALUES(:key,:endpoint,CAST(:params AS JSONB),CAST(:response AS JSONB),:status,:error,:count)
                ON CONFLICT(request_key) DO UPDATE SET response=EXCLUDED.response,status=EXCLUDED.status,
                  error_message=EXCLUDED.error_message,record_count=EXCLUDED.record_count,fetched_at=NOW()
            """), {"key":key,"endpoint":endpoint,"params":json.dumps(parameters),"response":json.dumps(response),
                    "status":status,"error":error,"count":count})

    def record(self, season, kind, identity, payload, request_key, *, team=None, player=None, fixture=None, temporal="season", league=135):
        team_name = (payload.get("team") or {}).get("name") if isinstance(payload,dict) else None
        return {"league":league,"season":season,"kind":kind,"identity":str(identity),"team":team,"player":player,"fixture":fixture,
                "local_team":self.teams.get(canonical_team_name(team_name)) if team_name else None,
                "local_player":self.players.get(str(player)),"local_match":self.matches.get(str(fixture)),
                "temporal":temporal,"payload":json.dumps(payload,ensure_ascii=False),"key":request_key}

    def put(self, records, *, replace_fixture=None, request_scope=None):
        if not records and replace_fixture is None and request_scope is None:
            return 0
        with self.engine.begin() as connection:
            if request_scope is not None:
                season,key=request_scope
                connection.execute(text("DELETE FROM api_football_datasets WHERE season=:season AND request_key=:key"),{"season":season,"key":key})
            if replace_fixture is not None:
                season, fixture = replace_fixture
                connection.execute(text("DELETE FROM api_football_datasets WHERE season=:season AND external_fixture_id=:fixture AND kind IN ('fixture_event','fixture_team_statistics')"),
                                   {"season":season,"fixture":fixture})
            if records:
                connection.execute(text("""
                    INSERT INTO api_football_datasets(league_id,season,kind,external_id,external_team_id,
                      external_player_id,external_fixture_id,local_team_id,local_player_id,local_match_id,
                      temporal_scope,payload,request_key)
                    VALUES(:league,:season,:kind,:identity,:team,:player,:fixture,:local_team,:local_player,
                      :local_match,:temporal,CAST(:payload AS JSONB),:key)
                    ON CONFLICT(league_id,season,kind,external_id) DO UPDATE SET
                      payload=EXCLUDED.payload,request_key=EXCLUDED.request_key,imported_at=NOW(),
                      local_team_id=EXCLUDED.local_team_id,local_player_id=EXCLUDED.local_player_id,
                      local_match_id=EXCLUDED.local_match_id,temporal_scope=EXCLUDED.temporal_scope
                """), records)
        return len(records)

    def inventory(self):
        with self.engine.connect() as connection:
            return [dict(row) for row in connection.execute(text("""
              SELECT season,kind,temporal_scope,COUNT(*) AS records,
                COUNT(*) FILTER(WHERE local_player_id IS NOT NULL) AS linked_players,
                MIN(imported_at) AS first_import,MAX(imported_at) AS last_import
              FROM api_football_datasets GROUP BY season,kind,temporal_scope ORDER BY season DESC,kind
            """)).mappings()]

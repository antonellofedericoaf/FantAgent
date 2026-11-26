-- Public football data only. Credentials, headers and account responses are never stored.
CREATE TABLE api_football_responses (
 request_key TEXT PRIMARY KEY, endpoint TEXT NOT NULL, parameters JSONB NOT NULL,
 response JSONB, status TEXT NOT NULL CHECK(status IN ('complete','empty','error')),
 error_message TEXT, fetched_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 record_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE api_football_datasets (
 id BIGSERIAL PRIMARY KEY, league_id INTEGER NOT NULL, season TEXT NOT NULL,
 kind TEXT NOT NULL, external_id TEXT NOT NULL,
 external_team_id INTEGER, external_player_id INTEGER, external_fixture_id INTEGER,
 local_team_id INTEGER REFERENCES teams(id), local_player_id INTEGER REFERENCES players(id),
 local_match_id INTEGER REFERENCES matches(id),
 temporal_scope TEXT NOT NULL CHECK(temporal_scope IN ('season','current_snapshot','career')),
 payload JSONB NOT NULL, request_key TEXT REFERENCES api_football_responses(request_key),
 imported_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(league_id,season,kind,external_id)
);
CREATE INDEX api_football_dataset_kind_season ON api_football_datasets(season,kind);
CREATE INDEX api_football_dataset_player ON api_football_datasets(external_player_id,season) WHERE external_player_id IS NOT NULL;
CREATE INDEX api_football_dataset_team ON api_football_datasets(external_team_id,season) WHERE external_team_id IS NOT NULL;
CREATE INDEX api_football_dataset_fixture ON api_football_datasets(external_fixture_id) WHERE external_fixture_id IS NOT NULL;
CREATE TABLE api_football_bulk_runs (
 id TEXT PRIMARY KEY, requested_seasons JSONB NOT NULL,
 status TEXT NOT NULL, started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 finished_at TIMESTAMPTZ, requests_made INTEGER NOT NULL DEFAULT 0,
 requests_remaining INTEGER, summary JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE VIEW api_football_team_season_statistics AS
 SELECT season,league_id,external_team_id,local_team_id,
 payload->>'form' AS recent_form,
 NULLIF(payload#>>'{fixtures,played,total}','')::INTEGER AS played,
 NULLIF(payload#>>'{fixtures,wins,total}','')::INTEGER AS wins,
 NULLIF(payload#>>'{fixtures,draws,total}','')::INTEGER AS draws,
 NULLIF(payload#>>'{fixtures,loses,total}','')::INTEGER AS losses,
 NULLIF(payload#>>'{goals,for,total,total}','')::INTEGER AS goals_for,
 NULLIF(payload#>>'{goals,against,total,total}','')::INTEGER AS goals_against,
 payload,imported_at FROM api_football_datasets WHERE kind='team_season';
CREATE VIEW api_football_player_season_statistics AS
 SELECT season,league_id,external_player_id,external_team_id,local_player_id,
 NULLIF(payload#>>'{statistics,games,appearences}','')::INTEGER AS appearances,
 NULLIF(payload#>>'{statistics,games,lineups}','')::INTEGER AS starts,
 NULLIF(payload#>>'{statistics,games,minutes}','')::INTEGER AS minutes,
 NULLIF(payload#>>'{statistics,games,rating}','')::NUMERIC AS rating,
 NULLIF(payload#>>'{statistics,goals,total}','')::INTEGER AS goals,
 NULLIF(payload#>>'{statistics,goals,assists}','')::INTEGER AS assists,
 payload,imported_at FROM api_football_datasets WHERE kind='player_season';

INSERT INTO derived_data_revisions(table_name) VALUES('api_football_datasets') ON CONFLICT DO NOTHING;
CREATE TRIGGER derived_data_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE
 ON api_football_datasets FOR EACH STATEMENT EXECUTE FUNCTION mark_derived_data_changed();
